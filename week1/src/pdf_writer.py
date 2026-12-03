"""Tiny helper that turns lists of text lines into a real, text-selectable PDF.

Used to (1) build the synthetic test contracts and (2) rebuild the sample
contracts from plain text when only a text copy is available.
Every inner list in `pages` becomes one PDF page; each string is one line.
"""
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

MARGIN = 50
FONT = "Helvetica"


def lines_to_pdf(pages, out_path, font_size=9.5):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    width, height = letter
    pdf = canvas.Canvas(str(out_path), pagesize=letter)
    for lines in pages:
        size = font_size
        longest = max((stringWidth(l, FONT, size) for l in lines), default=0)
        if longest > width - 2 * MARGIN:           # shrink if a line is too wide
            size = size * (width - 2 * MARGIN) / longest
        leading = min(size + 3, (height - 2 * MARGIN) / max(len(lines), 1))
        y = height - MARGIN
        pdf.setFont(FONT, size)
        for line in lines:
            pdf.drawString(MARGIN, y, line)
            y -= leading
        pdf.showPage()
    pdf.save()
    return out_path


def text_to_pages(text):
    """Split a text copy of a contract into pages at its 'Page X of N' footers."""
    import re
    footer = re.compile(r"\bPage \d+ of \d+\s*$")
    pages, current = [], []
    for raw in text.splitlines():
        current.append(raw.rstrip())
        if footer.search(raw):
            pages.append(current)
            current = []
    if any(l.strip() for l in current):            # trailing lines (e.g. injection note)
        if pages:
            pages[-1].extend(current)
        else:
            pages.append(current)
    return pages
