
import hashlib
import io
import uuid

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy import select

from backend.app.api.routes import uploads
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.models.document_upload import DocumentUpload


def make_pdf_bytes() -> bytes:
    """Create a valid one-page PDF in memory."""
    buffer = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(buffer)
    return buffer.getvalue()


def test_upload_valid_pdf_creates_record_and_file(tmp_path, monkeypatch):
    """A valid PDF should be stored and recorded in the database."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)

    client = TestClient(app)
    filename = f"{uuid.uuid4()}.pdf"
    pdf_bytes = make_pdf_bytes()

    response = client.post(
        "/api/uploads",
        files={"file": (filename, pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 201

    data = response.json()
    assert data["filename"] == filename
    assert data["status"] == "uploaded"
    assert data["size_bytes"] == len(pdf_bytes)

    db = SessionLocal()
    record = None

    try:
        record = db.scalar(
            select(DocumentUpload).where(
                DocumentUpload.id == uuid.UUID(data["id"])
            )
        )

        assert record is not None
        assert record.storage_key.endswith(".pdf")
        assert record.file_size == len(pdf_bytes)
        assert record.sha256_checksum == hashlib.sha256(
            pdf_bytes
        ).hexdigest()

        # Use the storage key saved in the database.
        stored_file = tmp_path / record.storage_key
        assert stored_file.exists()
        assert stored_file.read_bytes() == pdf_bytes

    finally:
        try:
            if record is not None:
                db.delete(record)
                db.commit()
        finally:
            db.close()


def test_upload_rejects_text_file_named_pdf(tmp_path, monkeypatch):
    """A text file must not pass validation just because it ends in .pdf."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)

    client = TestClient(app)
    response = client.post(
        "/api/uploads",
        files={
            "file": (
                "fake.pdf",
                b"This is not a PDF document.",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_upload_rejects_empty_file(tmp_path, monkeypatch):
    """An empty upload should be rejected."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)

    client = TestClient(app)
    response = client.post(
        "/api/uploads",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_upload_rejects_oversized_file(tmp_path, monkeypatch):
    """An upload larger than 10 MiB should be rejected."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)

    client = TestClient(app)
    oversized_content = b"x" * (10 * 1024 * 1024 + 1)

    response = client.post(
        "/api/uploads",
        files={
            "file": (
                "large.pdf",
                oversized_content,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 413
    assert list(tmp_path.iterdir()) == []