import io
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.api.routes import uploads
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.models.customer import Customer
from backend.app.models.document_upload import DocumentUpload
from backend.app.models.purchase_order import PurchaseOrder
from backend.app.models.vendor import Vendor
from scripts.generate_samples import make_blank_pdf, make_text_pdf

client = TestClient(app)


def test_complete_supervised_pilot_workflow(tmp_path, monkeypatch):
    """Verify the full saved-order workflow with isolated, unique test data:
    1. Upload valid PO PDF
    2. Extract & persist to PostgreSQL
    3. Retrieve saved PO
    4. Edit a field and save
    5. Confirm change persists after a fresh database query
    6. Approve PO via explicit action (only when valid)
    7. Export approved order as CSV and verify fields
    8. Confirm duplicate processing is blocked
    """
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)

    # Use unique identifiers to ensure complete test isolation from real DB data
    unique_suffix = uuid.uuid4().hex[:8].upper()
    test_po_number = f"PILOT-PO-{unique_suffix}"
    test_buyer_name = f"Pilot Buyer {unique_suffix}"
    test_vendor_name = f"Pilot Vendor {unique_suffix}"

    pdf_lines = [
        "PURCHASE ORDER",
        f"Buyer: {test_buyer_name}",
        f"Vendor: {test_vendor_name}",
        f"PO Number: {test_po_number}",
        "Order Date: October 10, 2026",
        "Delivery Date: October 24, 2026",
        "Currency: USD",
        "Payment Terms: Net 30",
        "WH-4520 Industrial storage bins 20 $18.50 $370.00",
        "PK-1108 Protective packaging rolls 12 $24.00 $288.00",
        "GL-2040 Safety gloves, case of 100 5 $32.00 $160.00",
        "Subtotal: $818.00",
        "Tax: $65.44",
        "Shipping: $25.00",
        "Grand Total: $908.44",
    ]
    pdf_bytes = make_text_pdf(pdf_lines)

    # 1. Upload PO
    upload_resp = client.post(
        "/api/uploads",
        files={"file": (f"{test_po_number}.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201
    upload_id = upload_resp.json()["id"]

    po_id = None
    try:
        # 2. Extract and persist PO
        extract_resp = client.post(f"/api/uploads/{upload_id}/extract-po")
        assert extract_resp.status_code == 200
        extract_data = extract_resp.json()
        po_id = extract_data["purchase_order_id"]

        assert extract_data["validation_status"] == "passed_checks"
        assert extract_data["validation_issues"] == []
        assert extract_data["verified"] is False
        assert extract_data["purchase_order"]["status"] == "draft"
        assert len(extract_data["purchase_order"]["line_items"]) == 3

        # 3. Retrieve saved PO via API
        get_resp = client.get(f"/api/purchase-orders/{po_id}")
        assert get_resp.status_code == 200
        po_data = get_resp.json()
        assert po_data["po_number"] == test_po_number
        assert po_data["customer"]["name"] == test_buyer_name
        assert po_data["vendor"]["name"] == test_vendor_name

        # 4. Edit a field and save the change
        updated_terms = "Net 45 (Discount 2%)"
        update_resp = client.put(
            f"/api/purchase-orders/{po_id}",
            json={"payment_terms": updated_terms},
        )
        assert update_resp.status_code == 200
        assert update_resp.json()["payment_terms"] == updated_terms

        # 5. Confirm change persists after a FRESH database query
        db = SessionLocal()
        fresh_po = db.get(PurchaseOrder, uuid.UUID(po_id))
        assert fresh_po is not None
        assert fresh_po.payment_terms == updated_terms
        assert fresh_po.status == "draft"
        assert len(fresh_po.order_lines) == 3
        db.close()

        # 6. Approve purchase order only through explicit human action
        approve_resp = client.post(f"/api/purchase-orders/{po_id}/approve")
        assert approve_resp.status_code == 200
        approved_data = approve_resp.json()
        assert approved_data["status"] == "approved"
        assert approved_data["verified"] is True

        # Verify fresh DB reflects approved status
        db = SessionLocal()
        recheck_po = db.get(PurchaseOrder, uuid.UUID(po_id))
        assert recheck_po.status == "approved"
        db.close()

        # 7. Export approved order as CSV and verify fields
        csv_resp = client.get(f"/api/purchase-orders/{po_id}/export-csv")
        assert csv_resp.status_code == 200
        assert csv_resp.headers["content-type"].startswith("text/csv")
        csv_content = csv_resp.text
        assert test_po_number in csv_content
        assert test_buyer_name in csv_content
        assert test_vendor_name in csv_content
        assert "WH-4520" in csv_content
        assert "908.44" in csv_content

        # 8. Confirm processing the same uploaded document twice is blocked
        dup_resp = client.post(f"/api/uploads/{upload_id}/extract-po")
        assert dup_resp.status_code == 409
        assert "already been processed" in dup_resp.json()["detail"].lower()

    finally:
        # Clean up only the records created by this test, preserving all other DB records
        cleanup_db = SessionLocal()
        try:
            if po_id:
                if po_obj := cleanup_db.get(PurchaseOrder, uuid.UUID(po_id)):
                    cleanup_db.delete(po_obj)
            if v_obj := cleanup_db.query(Vendor).filter(Vendor.name == test_vendor_name).first():
                cleanup_db.delete(v_obj)
            if c_obj := cleanup_db.query(Customer).filter(Customer.name == test_buyer_name).first():
                cleanup_db.delete(c_obj)
            if up_obj := cleanup_db.get(DocumentUpload, uuid.UUID(upload_id)):
                cleanup_db.delete(up_obj)
            cleanup_db.commit()
        finally:
            cleanup_db.close()


def test_invalid_totals_sample_flags_discrepancies(tmp_path, monkeypatch):
    """Invalid totals must be detected by business validations and block approval."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)

    unique_suffix = uuid.uuid4().hex[:8].upper()
    test_po_number = f"INV-PO-{unique_suffix}"
    test_buyer_name = f"Invalid Buyer {unique_suffix}"
    test_vendor_name = f"Invalid Vendor {unique_suffix}"

    invalid_lines = [
        "PURCHASE ORDER",
        f"Buyer: {test_buyer_name}",
        f"Vendor: {test_vendor_name}",
        f"PO Number: {test_po_number}",
        "Order Date: October 11, 2026",
        "Delivery Date: November 01, 2026",
        "Currency: USD",
        "Payment Terms: Net 30",
        "CP-100 Heavy Copper Wire 10 $50.00 $500.00",
        "CP-200 Conduit Tubes 5 $40.00 $999.00",  # Incorrect line total (5 * 40 != 999)
        "Subtotal: $700.00",                       # Incorrect subtotal
        "Tax: $50.00",
        "Shipping: $30.00",
        "Grand Total: $1200.00",                   # Incorrect grand total
    ]
    pdf_bytes = make_text_pdf(invalid_lines)

    upload_resp = client.post(
        "/api/uploads",
        files={"file": (f"{test_po_number}.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201
    upload_id = upload_resp.json()["id"]

    po_id = None
    try:
        extract_resp = client.post(f"/api/uploads/{upload_id}/extract-po")
        assert extract_resp.status_code == 200
        data = extract_resp.json()
        po_id = data["purchase_order_id"]

        assert data["validation_status"] == "need_review"
        assert len(data["validation_issues"]) > 0
        assert any("does not match" in issue for issue in data["validation_issues"])

        # Approval must be BLOCKED when calculation discrepancies exist
        approve_resp = client.post(f"/api/purchase-orders/{po_id}/approve")
        assert approve_resp.status_code == 400
        assert "unresolved validation issues" in approve_resp.json()["detail"]["message"].lower()

    finally:
        cleanup_db = SessionLocal()
        try:
            if po_id:
                if po_obj := cleanup_db.get(PurchaseOrder, uuid.UUID(po_id)):
                    cleanup_db.delete(po_obj)
            if v_obj := cleanup_db.query(Vendor).filter(Vendor.name == test_vendor_name).first():
                cleanup_db.delete(v_obj)
            if c_obj := cleanup_db.query(Customer).filter(Customer.name == test_buyer_name).first():
                cleanup_db.delete(c_obj)
            if up_obj := cleanup_db.get(DocumentUpload, uuid.UUID(upload_id)):
                cleanup_db.delete(up_obj)
            cleanup_db.commit()
        finally:
            cleanup_db.close()


def test_missing_fields_sample_handling(tmp_path, monkeypatch):
    """Missing fields sample document fails persistence cleanly without database corruption."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)

    unique_suffix = uuid.uuid4().hex[:8].upper()
    test_buyer_name = f"Missing Buyer {unique_suffix}"

    # Missing PO Number and Vendor
    missing_lines = [
        "PURCHASE ORDER",
        f"Buyer: {test_buyer_name}",
        "Order Date: October 12, 2026",
        "Currency: USD",
        "BX-01 Packing Boxes 100 $2.00 $200.00",
        "Subtotal: $200.00",
        "Tax: $16.00",
        "Shipping: $10.00",
        "Grand Total: $226.00",
    ]
    pdf_bytes = make_text_pdf(missing_lines)

    upload_resp = client.post(
        "/api/uploads",
        files={"file": ("missing_fields.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201
    upload_id = upload_resp.json()["id"]

    try:
        extract_resp = client.post(f"/api/uploads/{upload_id}/extract-po")
        assert extract_resp.status_code == 422
        assert "missing required field" in extract_resp.json()["detail"].lower()
    finally:
        cleanup_db = SessionLocal()
        try:
            if up_obj := cleanup_db.get(DocumentUpload, uuid.UUID(upload_id)):
                cleanup_db.delete(up_obj)
                cleanup_db.commit()
        finally:
            cleanup_db.close()


def test_scanned_unreadable_pdf_rejection(tmp_path, monkeypatch):
    """Scanned PDF with no extractable text returns 422 OCR requirement notice."""
    monkeypatch.setattr(uploads, "STORAGE_DIR", tmp_path)

    pdf_bytes = make_blank_pdf()

    upload_resp = client.post(
        "/api/uploads",
        files={"file": ("scanned_blank.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201
    upload_id = upload_resp.json()["id"]

    try:
        extract_resp = client.post(f"/api/uploads/{upload_id}/extract-po")
        assert extract_resp.status_code == 422
        assert "OCR" in extract_resp.json()["detail"]
    finally:
        cleanup_db = SessionLocal()
        try:
            if up_obj := cleanup_db.get(DocumentUpload, uuid.UUID(upload_id)):
                cleanup_db.delete(up_obj)
                cleanup_db.commit()
        finally:
            cleanup_db.close()
