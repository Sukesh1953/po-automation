import io
import uuid
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy import select

from backend.app.api.routes import uploads
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.models.customer import Customer
from backend.app.models.document_upload import DocumentUpload
from backend.app.models.order_line import OrderLine
from backend.app.models.purchase_order import PurchaseOrder
from backend.app.models.vendor import Vendor


SAMPLE_VALID_PO_TEXT = """
PURCHASE ORDER
Buyer: Acme Industrial Supplies
Vendor: Global Tool Supply
PO Number: PO-PERSIST-1001
Order Date: October 10, 2026
Delivery Date: October 25, 2026
Currency: USD
Payment Terms: Net 30
SKU         Description             Quantity  Unit Price  Total
TL-101      Heavy Duty Drill               2     $150.00  $300.00
TL-202      Drill Bit Set                  5      $20.00  $100.00
Subtotal: $400.00
Tax: $32.00
Shipping: $20.00
Grand Total: $452.00
"""


def create_dummy_pdf() -> bytes:
    buffer = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    writer.write(buffer)
    return buffer.getvalue()


@pytest.fixture
def clean_db():
    db = SessionLocal()
    yield db
    db.close()


def test_extract_and_persist_po_success(tmp_path, monkeypatch, clean_db):
    """Test successful extraction, validation, and database persistence."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)
    client = TestClient(app)

    # Mock extract_text_from_pdf to return SAMPLE_VALID_PO_TEXT
    monkeypatch.setattr(
        uploads,
        "extract_text_from_pdf",
        lambda path: {"page_count": 1, "text": SAMPLE_VALID_PO_TEXT},
    )

    pdf_bytes = create_dummy_pdf()
    upload_resp = client.post(
        "/api/uploads",
        files={"file": ("persist_test.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201
    upload_id = upload_resp.json()["id"]

    extract_resp = client.post(f"/api/uploads/{upload_id}/extract-po")
    assert extract_resp.status_code == 200

    data = extract_resp.json()
    assert "purchase_order_id" in data
    po_id = uuid.UUID(data["purchase_order_id"])
    assert data["upload_id"] == upload_id
    assert data["validation_status"] == "passed_checks"
    assert data["verified"] is False
    assert len(data["purchase_order"]["line_items"]) == 2

    # Verify database persistence
    db = SessionLocal()
    try:
        po = db.get(PurchaseOrder, po_id)
        assert po is not None
        assert po.po_number == "PO-PERSIST-1001"
        assert po.status == "draft"
        assert po.currency == "USD"
        assert po.subtotal == Decimal("400.0000")
        assert po.tax_amount == Decimal("32.0000")
        assert po.shipping_amount == Decimal("20.0000")
        assert po.grand_total == Decimal("452.0000")

        # Verify vendor & customer relationships
        assert po.vendor is not None
        assert po.vendor.name == "Global Tool Supply"
        assert po.customer is not None
        assert po.customer.name == "Acme Industrial Supplies"

        # Verify line items
        assert len(po.order_lines) == 2
        line1 = po.order_lines[0]
        assert line1.sku == "TL-101"
        assert line1.quantity == Decimal("2.0000")
        assert line1.unit_price == Decimal("150.0000")
        assert line1.line_total == Decimal("300.0000")

        # Verify DocumentUpload status
        upload_record = db.get(DocumentUpload, uuid.UUID(upload_id))
        assert upload_record.status == "processed"
        assert po.upload_id == upload_record.id

    finally:
        # Cleanup
        if po := db.get(PurchaseOrder, po_id):
            db.delete(po)
        if v := db.query(Vendor).filter(Vendor.name == "Global Tool Supply").first():
            db.delete(v)
        if c := db.query(Customer).filter(Customer.name == "Acme Industrial Supplies").first():
            db.delete(c)
        if up := db.get(DocumentUpload, uuid.UUID(upload_id)):
            db.delete(up)
        db.commit()
        db.close()


def test_extract_and_persist_duplicate_prevention(tmp_path, monkeypatch):
    """Calling extract-po again on a processed upload should return 409 Conflict."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)
    client = TestClient(app)

    monkeypatch.setattr(
        uploads,
        "extract_text_from_pdf",
        lambda path: {"page_count": 1, "text": SAMPLE_VALID_PO_TEXT},
    )

    pdf_bytes = create_dummy_pdf()
    upload_resp = client.post(
        "/api/uploads",
        files={"file": ("duplicate_test.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201
    upload_id = upload_resp.json()["id"]

    # First call succeeds
    first_resp = client.post(f"/api/uploads/{upload_id}/extract-po")
    assert first_resp.status_code == 200
    po_id = uuid.UUID(first_resp.json()["purchase_order_id"])

    # Second call returns 409 Conflict
    second_resp = client.post(f"/api/uploads/{upload_id}/extract-po")
    assert second_resp.status_code == 409
    assert "already been processed" in second_resp.json()["detail"]

    # Cleanup
    db = SessionLocal()
    try:
        if po := db.get(PurchaseOrder, po_id):
            db.delete(po)
        if v := db.query(Vendor).filter(Vendor.name == "Global Tool Supply").first():
            db.delete(v)
        if c := db.query(Customer).filter(Customer.name == "Acme Industrial Supplies").first():
            db.delete(c)
        if up := db.get(DocumentUpload, uuid.UUID(upload_id)):
            db.delete(up)
        db.commit()
    finally:
        db.close()


def test_extract_and_persist_failure_missing_fields(tmp_path, monkeypatch):
    """If required fields are missing from extraction, persistence fails and rollback occurs."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)
    client = TestClient(app)

    # Document text with no extractable fields
    monkeypatch.setattr(
        uploads,
        "extract_text_from_pdf",
        lambda path: {"page_count": 1, "text": "This document contains no PO data whatsoever."},
    )

    pdf_bytes = create_dummy_pdf()
    upload_resp = client.post(
        "/api/uploads",
        files={"file": ("invalid_po.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201
    upload_id = upload_resp.json()["id"]

    extract_resp = client.post(f"/api/uploads/{upload_id}/extract-po")
    assert extract_resp.status_code == 422
    assert "missing required field" in extract_resp.json()["detail"].lower()

    # Verify upload status remains "uploaded" and no PO created
    db = SessionLocal()
    try:
        upload_record = db.get(DocumentUpload, uuid.UUID(upload_id))
        assert upload_record.status == "uploaded"
        pos = db.query(PurchaseOrder).filter(PurchaseOrder.upload_id == uuid.UUID(upload_id)).all()
        assert len(pos) == 0
        db.delete(upload_record)
        db.commit()
    finally:
        db.close()


def test_extract_and_persist_transaction_rollback_on_db_error(tmp_path, monkeypatch):
    """If an error occurs while saving, the transaction rolls back cleanly without partial records."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)
    client = TestClient(app)

    monkeypatch.setattr(
        uploads,
        "extract_text_from_pdf",
        lambda path: {"page_count": 1, "text": SAMPLE_VALID_PO_TEXT},
    )

    pdf_bytes = create_dummy_pdf()
    upload_resp = client.post(
        "/api/uploads",
        files={"file": ("rollback_test.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201
    upload_id = upload_resp.json()["id"]

    from sqlalchemy.orm import Session as OrmSession

    # Simulate database error on commit
    with patch.object(OrmSession, "commit", side_effect=Exception("Database connection dropped")):
        extract_resp = client.post(f"/api/uploads/{upload_id}/extract-po")
        assert extract_resp.status_code == 500
        detail = extract_resp.json()["detail"]
        assert "Database connection dropped" not in detail
        assert detail == "Database error while saving purchase order."


    # Verify no partial PO record exists
    db = SessionLocal()
    try:
        upload_record = db.get(DocumentUpload, uuid.UUID(upload_id))
        assert upload_record.status == "uploaded"
        pos = db.query(PurchaseOrder).filter(PurchaseOrder.upload_id == uuid.UUID(upload_id)).all()
        assert len(pos) == 0
        db.delete(upload_record)
        db.commit()
    finally:
        db.close()
