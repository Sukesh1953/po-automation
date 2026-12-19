
from pathlib import Path

from backend.app.services import pdf_extractor


def test_extract_text_from_pdf(tmp_path, monkeypatch):
    """Extracted page text should be combined in page order."""

    class FakePage:
        def __init__(self, text):
            self.text = text

        def extract_text(self):
            return self.text

    class FakePdfReader:
        def __init__(self, file_path, strict=True):
            assert file_path == str(pdf_path)
            assert strict is True
            self.pages = [
                FakePage("Purchase Order: PO-1001"),
                FakePage("Vendor: Example Supplies"),
            ]

    pdf_path = tmp_path / "sample.pdf"
    pdf_path.write_bytes(b"placeholder")

    monkeypatch.setattr(
        pdf_extractor,
        "PdfReader",
        FakePdfReader,
    )

    result = pdf_extractor.extract_text_from_pdf(pdf_path)

    assert result["page_count"] == 2
    assert result["text"] == (
        "Purchase Order: PO-1001\n\n"
        "Vendor: Example Supplies"
    )


def test_extract_text_handles_page_without_text(tmp_path, monkeypatch):
    """A page with no extractable text should not cause an error."""

    class FakePage:
        def extract_text(self):
            return None

    class FakePdfReader:
        def __init__(self, file_path, strict=True):
            self.pages = [FakePage()]

    pdf_path = tmp_path / "scanned.pdf"
    pdf_path.write_bytes(b"placeholder")

    monkeypatch.setattr(
        pdf_extractor,
        "PdfReader",
        FakePdfReader,
    )

    result = pdf_extractor.extract_text_from_pdf(pdf_path)

    assert result["page_count"] == 1
    assert result["text"] == ""