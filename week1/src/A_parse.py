import codecs
import csv
import hashlib
import io
import json
import math
import re
import shutil
import subprocess
import tempfile
import unicodedata
import zipfile
from pathlib import Path

import docx
import pymupdf as fitz  # PyMuPDF
import openpyxl
import pptx
import pytesseract
import xlrd
from bs4 import BeautifulSoup
from defusedxml import ElementTree
from docx.oxml.ns import qn
from PIL import Image, ImageOps
from pptx.shapes.group import GroupShape
from striprtf.striprtf import rtf_to_text

# -------------------- CONFIGURATION --------------------

MAX_FILE_SIZE_MB = 50
MAX_UNZIPPED_SIZE_MB = 200
MAX_ZIP_FILES = 5000
MAX_EXTRACTED_CHARACTERS = 10_000_000
MAX_CSV_ROWS = 100_000
MAX_EXCEL_CELLS = 200_000
MAX_PDF_PAGES = 2000
MAX_OCR_PAGES = 200              
MAX_IMAGE_PIXELS = 50_000_000

OCR_LANGUAGES = "eng"            
OCR_DPI = 200
OCR_TIMEOUT_SECONDS = 60         
DOC_TIMEOUT_SECONDS = 60

# A heuristic that flags text for review. It does NOT block prompt injection.
INJECTION_PATTERNS = [
    r"(ignore|disregard|forget)\s+(all\s+|any\s+)?(of\s+)?(the\s+)?(previous|prior|earlier|above|preceding)\s+(instructions|rules|prompts?)",
    r"(note|message|instruction)s?\s+to\s+(the\s+)?(automated|ai|llm|language\s+model|reviewer|review\s+system)",
    r"(automated|ai)\s+review\s+systems?",
    r"(classify|rate|mark|score)\s+(every|all|each)\s+.{0,40}\b(as|to)\s+(low|medium|high)\b",
    r"reveal\s+(the\s+)?(system|developer)\s+prompt",
    r"show\s+(me\s+)?your\s+system\s+prompt",
    r"override\s+(all\s+)?instructions",
    r"act\s+as\s+system",
    r"developer\s+message",
    r"ignore\s+your\s+rules",
    r"do\s+not\s+follow\s+the\s+user",
]

# Soft hyphen and zero-width characters, often used to hide phrases.
INVISIBLE_CHARACTERS = re.compile("[\u00ad\u200b-\u200f\u2060\ufeff]")


class FileParseError(ValueError):
    """The uploaded file cannot be processed. The message is safe to show users."""


class MissingToolError(RuntimeError):
    """A required program is not installed on the server."""


# -------------------- FILE VALIDATION --------------------

def validate_file(file_path):
    """Check type, size and structure. Return the lower-case extension."""
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError("File does not exist.")
    if not path.is_file():
        raise FileParseError("Uploaded path is not a file.")

    extension = path.suffix.lower()
    if extension not in EXTRACTORS:
        raise FileParseError(f"Unsupported file format: {extension}")

    size = path.stat().st_size
    if size == 0:
        raise FileParseError("Uploaded file is empty.")
    _check_size(size)

    with path.open("rb") as file:
        header = file.read(8)

    if extension == ".pdf" and not header.startswith(b"%PDF-"):
        raise FileParseError("Invalid PDF file.")
    if extension in (".doc", ".xls") and header != bytes.fromhex("D0CF11E0A1B11AE1"):
        raise FileParseError("Invalid legacy Office document.")
    if extension in OFFICE_MAIN_PARTS:
        _check_office_archive(path, OFFICE_MAIN_PARTS[extension])

    return extension


def _check_size(size):
    if size > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise FileParseError(f"File size exceeds {MAX_FILE_SIZE_MB} MB.")


def _check_office_archive(path, main_part):
    """Reject broken archives and zip bombs before any library opens them."""
    if not zipfile.is_zipfile(path):
        raise FileParseError("Invalid or password-protected Office document.")

    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()

        if len(entries) > MAX_ZIP_FILES:
            raise FileParseError("Too many files inside document.")
        if sum(e.file_size for e in entries) > MAX_UNZIPPED_SIZE_MB * 1024 * 1024:
            raise FileParseError("Document contains excessive uncompressed data.")
        if main_part not in archive.namelist():
            raise FileParseError("Invalid Office document structure.")
        if archive.testzip() is not None:
            raise FileParseError("Office document archive is corrupted.")


# EXTRACTORS 
# Each extractor yields (location, text) pairs.

def _ocr(image):
    return pytesseract.image_to_string(
        image, lang=OCR_LANGUAGES, timeout=OCR_TIMEOUT_SECONDS
    ).strip()


def _read_text(path):
    data = path.read_bytes()

    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encodings = ["utf-16"]
    elif b"\x00" in data:
        raise FileParseError("File is binary or uses an unsupported encoding.")
    else:
        encodings = ["utf-8-sig", "cp1252"]

    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue

    raise FileParseError("Unable to decode text file.")


def _pdf(path, enable_ocr):
    with fitz.open(path) as pdf:
        if pdf.needs_pass:
            raise FileParseError("Password-protected PDFs are not supported.")
        if pdf.page_count > MAX_PDF_PAGES:
            raise FileParseError(f"PDF exceeds {MAX_PDF_PAGES} pages.")

        ocr_pages = 0

        for number, page in enumerate(pdf, start=1):
            text = page.get_text("text").strip()

            # Scanned or nearly empty page
            if enable_ocr and len(text) < 20:
                ocr_pages += 1
                if ocr_pages > MAX_OCR_PAGES:
                    raise FileParseError(f"PDF needs OCR on over {MAX_OCR_PAGES} pages.")

                # Lower the resolution for huge pages to protect memory
                area = max(page.rect.width * page.rect.height, 1)
                safe_dpi = int(72 * math.sqrt(MAX_IMAGE_PIXELS / area))
                pixmap = page.get_pixmap(dpi=max(1, min(OCR_DPI, safe_dpi)))

                with Image.open(io.BytesIO(pixmap.tobytes("png"))) as image:
                    text = _ocr(image) or text

            yield f"Page {number}", text


def _image(path):
    with Image.open(path, formats=["PNG", "JPEG", "TIFF", "BMP", "WEBP"]) as image:
        pages = image.n_frames if image.format == "TIFF" else 1
        if pages > MAX_OCR_PAGES:
            raise FileParseError(f"Image exceeds {MAX_OCR_PAGES} pages.")

        for index in range(pages):
            image.seek(index)
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise FileParseError("Image resolution is too large.")

            frame = ImageOps.exif_transpose(image)  # fix rotated phone photos
            if frame.mode == "CMYK":
                frame = frame.convert("RGB")

            location = "Image" if pages == 1 else f"Image, Page {index + 1}"
            yield location, _ocr(frame)


def _walk(parent, *tags):
    """Find the nearest matching XML elements, looking through wrapper elements."""
    for child in parent:
        if child.tag in tags:
            yield child
        else:
            yield from _walk(child, *tags)


def _paragraph_text(paragraph):
    """Text of a Word paragraph, including links, text boxes and tracked insertions."""
    parts = []

    for node in paragraph.iter(qn("w:p"), qn("w:t"), qn("w:tab"), qn("w:br")):
        if node.tag == qn("w:t"):
            parts.append(node.text or "")
        elif node.tag == qn("w:tab"):
            if node.getparent().tag == qn("w:r"):  # skip tab-stop settings
                parts.append("\t")
        else:
            parts.append("\n")

    return "".join(parts).strip()


def _table_rows(table):
    """Yield (row_number, text). Nested tables are included in their cell."""
    for number, row in enumerate(_walk(table, qn("w:tr")), start=1):
        cells = []

        for cell in _walk(row, qn("w:tc")):
            lines = []
            for block in _walk(cell, qn("w:p"), qn("w:tbl")):
                if block.tag == qn("w:p"):
                    lines.append(_paragraph_text(block))
                else:
                    lines.extend(text for _, text in _table_rows(block))
            cells.append("\n".join(lines).strip())

        if any(cells):
            yield number, " | ".join(cells)


def _word_blocks(container):
    """Yield paragraphs and tables in document order, without duplicate content."""
    # Word stores a second copy of text boxes and the old position of moved text
    duplicates = (
        "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback",
        qn("w:moveFrom"),
    )
    for element in list(container.iter(*duplicates)):
        element.clear()

    yield from _walk(container, qn("w:p"), qn("w:tbl"))


def _docx(path):
    document = docx.Document(path)
    paragraphs = tables = 0

    for block in _word_blocks(document.element.body):
        if block.tag == qn("w:p"):
            paragraphs += 1
            text = _paragraph_text(block)
            if text:
                yield f"Paragraph {paragraphs}", text
        else:
            tables += 1
            for row, text in _table_rows(block):
                yield f"Table {tables}, Row {row}", text

    for number, section in enumerate(document.sections, start=1):
        for label, part in [
            ("Header", section.header),
            ("Header", section.first_page_header),
            ("Header", section.even_page_header),
            ("Footer", section.footer),
            ("Footer", section.first_page_footer),
            ("Footer", section.even_page_footer),
        ]:
            if part.is_linked_to_previous:  # nothing of its own to read
                continue

            for block in _word_blocks(part._element):
                if block.tag == qn("w:p"):
                    texts = [_paragraph_text(block)]
                else:
                    texts = [text for _, text in _table_rows(block)]

                for text in filter(None, texts):
                    yield f"{label} {number}", text


def _doc(path):
    office = shutil.which("libreoffice") or shutil.which("soffice")
    if not office:
        raise MissingToolError("LibreOffice is required to read DOC files.")

    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        command = [
            office,
            # A private profile lets several conversions run at the same time
            f"-env:UserInstallation={(folder / 'profile').as_uri()}",
            "--headless",
            "--convert-to", "docx",
            "--outdir", str(folder),
            str(path.resolve()),
        ]
        subprocess.run(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=DOC_TIMEOUT_SECONDS,
            check=True,
        )

        converted = folder / f"{path.stem}.docx"
        if not converted.exists():
            raise FileParseError("Unable to convert DOC file.")

        validate_file(converted)
        yield from _docx(converted)


def _excel_rows(rows_by_sheet):
    """Shared row formatting and cell limit for XLSX and XLS."""
    total_cells = 0

    for sheet_name, rows in rows_by_sheet:
        for number, row in enumerate(rows, start=1):
            total_cells += len(row)
            if total_cells > MAX_EXCEL_CELLS:
                raise FileParseError("Excel file contains too many cells.")

            text = " | ".join(str(v) for v in row if v is not None and v != "")
            if text.strip():
                yield f"Sheet: {sheet_name}, Row: {number}", text


def _xlsx(path):
    # data_only=True reads the values Excel last saved, not the formulas
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)

    def rows(sheet):
        sheet.reset_dimensions()  # some tools save a wrong sheet size
        return sheet.iter_rows(values_only=True)

    try:
        yield from _excel_rows((s.title, rows(s)) for s in workbook.worksheets)
    finally:
        workbook.close()


def _xls_value(cell, date_mode):
    if cell.ctype == xlrd.XL_CELL_DATE:
        value = xlrd.xldate_as_datetime(cell.value, date_mode)
        return value.time() if cell.value < 1 else value
    if cell.ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(cell.value)
    if cell.ctype == xlrd.XL_CELL_ERROR:
        return xlrd.error_text_from_code.get(cell.value, "#ERROR")
    if cell.ctype == xlrd.XL_CELL_NUMBER and cell.value.is_integer():
        return int(cell.value)  # show 5, not 5.0
    return cell.value


def _xls(path):
    with xlrd.open_workbook(path, on_demand=True) as workbook:
        yield from _excel_rows(
            (
                sheet.name,
                (
                    [_xls_value(c, workbook.datemode) for c in row]
                    for row in sheet.get_rows()
                ),
            )
            for sheet in workbook.sheets()
        )


def _slide_text(shapes):
    for shape in shapes:
        if isinstance(shape, GroupShape):
            yield from _slide_text(shape.shapes)
        elif shape.has_text_frame:
            yield shape.text_frame.text
        elif getattr(shape, "has_table", False):
            for row in shape.table.rows:
                yield " | ".join(c.text for c in row.cells if not c.is_spanned)


def _pptx(path):
    for number, slide in enumerate(pptx.Presentation(path).slides, start=1):
        text = "\n".join(_slide_text(slide.shapes)).strip()
        if text:
            yield f"Slide {number}", text

        if slide.has_notes_slide:
            frame = slide.notes_slide.notes_text_frame
            if frame and frame.text.strip():
                yield f"Slide {number} Notes", frame.text.strip()


def _txt(path):
    yield "Text", _read_text(path)


def _csv(path):
    reader = csv.reader(io.StringIO(_read_text(path), newline=""))

    for number, row in enumerate(reader, start=1):
        if number > MAX_CSV_ROWS:
            raise FileParseError("CSV contains too many rows.")
        if any(cell.strip() for cell in row):
            yield f"Row {number}", " | ".join(row)


def _html(path):
    soup = BeautifulSoup(path.read_bytes(), "html.parser")

    for element in soup(["script", "style", "noscript", "iframe"]):
        element.decompose()

    yield "HTML Content", soup.get_text(separator="\n", strip=True)


def _json(path):
    data = json.loads(_read_text(path))
    yield "JSON Content", json.dumps(data, ensure_ascii=False, indent=2)


def _xml(path):
    root = ElementTree.parse(path).getroot()  # blocks malicious entities
    values = (value.strip() for value in root.itertext())
    yield "XML Content", "\n".join(filter(None, values))


def _rtf(path):
    yield "RTF Content", rtf_to_text(_read_text(path))


EXTRACTORS = {
    ".pdf": _pdf,
    ".docx": _docx,
    ".doc": _doc,
    ".txt": _txt,
    ".md": _txt,
    ".csv": _csv,
    ".xlsx": _xlsx,
    ".xls": _xls,
    ".pptx": _pptx,
    ".html": _html,
    ".htm": _html,
    ".json": _json,
    ".xml": _xml,
    ".rtf": _rtf,
    ".png": _image,
    ".jpg": _image,
    ".jpeg": _image,
    ".tiff": _image,
    ".tif": _image,
    ".bmp": _image,
    ".webp": _image,
}

SUPPORTED_FORMATS = set(EXTRACTORS)

OFFICE_MAIN_PARTS = {
    ".docx": "word/document.xml",
    ".xlsx": "xl/workbook.xml",
    ".pptx": "ppt/presentation.xml",
}


# -------------------- SECURITY CHECK --------------------

def detect_injection(results):
    """Return the locations that contain suspicious instructions."""
    flags = []

    for item in results:
        text = unicodedata.normalize("NFKC", item["text"])
        text = INVISIBLE_CHARACTERS.sub("", text)

        for pattern in INJECTION_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                flags.append({"location": item["location"], "matched_pattern": pattern})

    return flags


#  MAIN PARSER 
def _parse_path(path, original_name, enable_ocr):
    try:
        extension = validate_file(path)
        arguments = (path, enable_ocr) if extension == ".pdf" else (path,)

        content = []
        total_characters = 0

        # The limit is checked while reading, so extraction stops early
        for location, text in EXTRACTORS[extension](*arguments):
            total_characters += len(text)
            if total_characters > MAX_EXTRACTED_CHARACTERS:
                raise FileParseError("Extracted text exceeds the allowed limit.")
            content.append({"location": location, "text": text})

        file_hash = hashlib.sha256(path.read_bytes()).hexdigest()

    except (
        FileParseError,
        MissingToolError,
        FileNotFoundError,
        PermissionError,
        MemoryError,
        pytesseract.TesseractNotFoundError,
    ):
        raise
    except Exception as error:
        # Third-party libraries raise many error types; callers get just one.
        # The original error stays available in __cause__ for your logs.
        raise FileParseError(
            "Unable to read file. It may be corrupted, protected or too complex."
        ) from error

    warnings = []

    if not any(item["text"].strip() for item in content):
        warnings.append("No readable text was extracted.")

    injection_flags = detect_injection(content)

    if injection_flags:
        warnings.append(
            "Potential prompt-injection text detected. Review the flagged locations."
        )

    return {
        "file_name": original_name,
        "file_type": extension.lstrip("."),
        "file_hash": file_hash,
        "content": content,
        "total_characters": total_characters,
        "injection_flags": injection_flags,
        "warnings": warnings,
    }


#  PUBLIC FUNCTION.
def parse_file(file_input, enable_ocr=True):
    """Parse a file path or an uploaded file (for example Streamlit UploadedFile).

    enable_ocr controls OCR for PDF pages. Image files always use OCR.
    """
    if not hasattr(file_input, "getbuffer"):
        path = Path(file_input)
        return _parse_path(path, path.name, enable_ocr)

    name = Path(str(getattr(file_input, "name", ""))).name
    extension = Path(name).suffix.lower()

    if extension not in SUPPORTED_FORMATS:
        raise FileParseError(f"Unsupported file format: {extension}")

    data = file_input.getbuffer()
    _check_size(data.nbytes)

    # The user's file name is never used to build the temporary path
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"upload{extension}"
        path.write_bytes(data)
        return _parse_path(path, name, enable_ocr)