import io
import uuid
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from backend.app.api.routes import uploads
from backend.app.core.config import settings
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.models.document_upload import DocumentUpload


def create_sample_pdf() -> bytes:
    buffer = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(buffer)
    return buffer.getvalue()


def test_auth_blocks_unauthorized_access_when_enabled(monkeypatch):
    """When AUTH_ENABLED is True, requests without a valid API key must be rejected with 401."""
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "AUTH_API_KEY", "client-secret-test-key-12345")

    client = TestClient(app)

    # 1. No key -> 401
    resp = client.get("/api/purchase-orders")
    assert resp.status_code == 401
    assert "Invalid or missing API key" in resp.json()["detail"]

    # 2. Invalid key -> 401
    resp_bad = client.get("/api/purchase-orders", headers={"X-API-Key": "wrong-key"})
    assert resp_bad.status_code == 401

    # 3. Valid X-API-Key -> 200
    resp_good = client.get(
        "/api/purchase-orders",
        headers={"X-API-Key": "client-secret-test-key-12345"},
    )
    assert resp_good.status_code == 200

    # 4. Valid Bearer Token -> 200
    resp_bearer = client.get(
        "/api/purchase-orders",
        headers={"Authorization": "Bearer client-secret-test-key-12345"},
    )
    assert resp_bearer.status_code == 200

    # 5. Public health check remains unauthenticated
    resp_health = client.get("/health")
    assert resp_health.status_code == 200

    # 6. Uploads endpoints require auth when enabled
    resp_upload_no_key = client.get("/api/uploads")
    assert resp_upload_no_key.status_code == 401

    # 7. File download endpoint requires auth when enabled
    fake_upload_id = uuid.uuid4()
    resp_file_no_key = client.get(f"/api/uploads/{fake_upload_id}/file")
    assert resp_file_no_key.status_code == 401

    # 8. Uploads endpoint succeeds with valid key
    resp_upload_good = client.get(
        "/api/uploads",
        headers={"X-API-Key": "client-secret-test-key-12345"},
    )
    assert resp_upload_good.status_code == 200



def test_path_traversal_filename_sanitization(tmp_path, monkeypatch):
    """Uploads with path traversal characters in filename are sanitized to basename only."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)
    client = TestClient(app)

    pdf_bytes = create_sample_pdf()
    traversal_filename = "../../../sensitive_file.pdf"

    resp = client.post(
        "/api/uploads",
        files={"file": (traversal_filename, pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["filename"] == "sensitive_file.pdf"
    assert "/" not in data["filename"]
    assert "\\" not in data["filename"]

    # Cleanup DB record
    db = SessionLocal()
    try:
        rec = db.get(DocumentUpload, uuid.UUID(data["id"]))
        if rec:
            db.delete(rec)
            db.commit()
    finally:
        db.close()


def test_secure_file_download_endpoint(tmp_path, monkeypatch):
    """GET /api/uploads/{id}/file securely streams stored PDF file."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)
    client = TestClient(app)

    pdf_bytes = create_sample_pdf()
    upload_resp = client.post(
        "/api/uploads",
        files={"file": ("secure_test.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201
    upload_id = upload_resp.json()["id"]

    # Fetch file
    file_resp = client.get(f"/api/uploads/{upload_id}/file")
    assert file_resp.status_code == 200
    assert file_resp.headers["content-type"] == "application/pdf"
    assert file_resp.content == pdf_bytes

    # Nonexistent ID returns 404
    fake_id = uuid.uuid4()
    not_found = client.get(f"/api/uploads/{fake_id}/file")
    assert not_found.status_code == 404

    # Cleanup
    db = SessionLocal()
    try:
        rec = db.get(DocumentUpload, uuid.UUID(upload_id))
        if rec:
            db.delete(rec)
            db.commit()
    finally:
        db.close()
