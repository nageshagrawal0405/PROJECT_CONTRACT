"""Only needed if data/contracts/pdf holds plain-text copies instead of real PDFs.
Rebuilds proper PDFs in place (page breaks follow the 'Page X of N' footers)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pdf_writer import lines_to_pdf, text_to_pages

for pdf in sorted((ROOT / "data" / "contracts" / "pdf").glob("*.pdf")):
    raw = pdf.read_bytes()
    if raw.startswith(b"%PDF-"):
        print("already a real PDF:", pdf.name)
        continue
    text = raw.decode("utf-8-sig")
    lines_to_pdf(text_to_pages(text), pdf)
    print("rebuilt:", pdf.name)
