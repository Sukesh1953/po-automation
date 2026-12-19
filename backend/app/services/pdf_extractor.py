
from pathlib import Path

from pypdf import PdfReader


def extract_text_from_pdf(file_path: Path) -> dict:
    """Extract text from each page of a PDF file."""
    reader = PdfReader(str(file_path), strict=True)

    page_texts = []

    for page in reader.pages:
        text = page.extract_text()
        page_texts.append(text or "")

    return {
        "page_count": len(reader.pages),
        "text": "\n\n".join(page_texts).strip(),
    }