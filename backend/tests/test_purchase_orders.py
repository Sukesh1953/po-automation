import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.models.customer import Customer
from backend.app.models.order_line import OrderLine
from backend.app.models.purchase_order import PurchaseOrder
from backend.app.models.vendor import Vendor


client = TestClient(app)


@pytest.fixture
def sample_po_in_db():
    db = SessionLocal()
    vendor = Vendor(name="Fasteners Inc", email="sales@fasteners.example")
    customer = Customer(name="Metro Builders", email="buyer@metro.example")
    db.add_all([vendor, customer])
    db.flush()

    import datetime

    po = PurchaseOrder(
        po_number=f"PO-TEST-{uuid.uuid4().hex[:6]}",
        vendor_id=vendor.id,
        customer_id=customer.id,
        po_date=datetime.date(2026, 10, 10),
        requested_delivery_date=datetime.date(2026, 10, 24),
        currency="USD",
        status="draft",
        subtotal=Decimal("200.0000"),
        tax_amount=Decimal("16.0000"),
        shipping_amount=Decimal("10.0000"),
        discount_amount=Decimal("0.0000"),
        grand_total=Decimal("226.0000"),
    )
    po.order_lines.append(
        OrderLine(
            line_number=1,
            sku="SCR-10",
            description="Box of Screws",
            quantity=Decimal("10.0000"),
            unit="box",
            unit_price=Decimal("20.0000"),
            line_total=Decimal("200.0000"),
        )
    )
    db.add(po)
    db.commit()
    db.refresh(po)
    po_id = po.id
    vendor_id = vendor.id
    customer_id = customer.id
    db.close()

    yield str(po_id)

    # Cleanup
    db = SessionLocal()
    if p := db.get(PurchaseOrder, po_id):
        db.delete(p)
    if v := db.get(Vendor, vendor_id):
        db.delete(v)
    if c := db.get(Customer, customer_id):
        db.delete(c)
    db.commit()
    db.close()


def test_list_and_get_purchase_order(sample_po_in_db):
    resp = client.get("/api/purchase-orders")
    assert resp.status_code == 200
    orders = resp.json()
    assert any(o["id"] == sample_po_in_db for o in orders)

    # Get single
    resp_single = client.get(f"/api/purchase-orders/{sample_po_in_db}")
    assert resp_single.status_code == 200
    data = resp_single.json()
    assert data["id"] == sample_po_in_db
    assert data["vendor"]["name"] == "Fasteners Inc"
    assert data["customer"]["name"] == "Metro Builders"
    assert len(data["line_items"]) == 1
    assert data["line_items"][0]["sku"] == "SCR-10"
    assert data["status"] == "draft"
    assert data["verified"] is False
    assert data["validation_status"] == "passed_checks"


def test_update_purchase_order(sample_po_in_db):
    update_data = {
        "payment_terms": "Net 60",
        "grand_total": 226.0,
        "line_items": [
            {
                "line_number": 1,
                "sku": "SCR-10-UPDATED",
                "description": "Premium Box of Screws",
                "quantity": 10.0,
                "unit": "box",
                "unit_price": 20.0,
                "line_total": 200.0,
            }
        ],
    }
    resp = client.put(f"/api/purchase-orders/{sample_po_in_db}", json=update_data)
    assert resp.status_code == 200
    data = resp.json()
    assert data["payment_terms"] == "Net 60"
    assert data["line_items"][0]["sku"] == "SCR-10-UPDATED"
    assert data["line_items"][0]["description"] == "Premium Box of Screws"


def test_approve_purchase_order_flow(sample_po_in_db):
    # Initial status is draft, verified is false
    get_resp = client.get(f"/api/purchase-orders/{sample_po_in_db}")
    assert get_resp.json()["status"] == "draft"
    assert get_resp.json()["verified"] is False

    # Approve
    approve_resp = client.post(f"/api/purchase-orders/{sample_po_in_db}/approve")
    assert approve_resp.status_code == 200
    approved_data = approve_resp.json()
    assert approved_data["status"] == "approved"
    assert approved_data["verified"] is True

    # Check persistence of approval
    recheck_resp = client.get(f"/api/purchase-orders/{sample_po_in_db}")
    assert recheck_resp.json()["status"] == "approved"
    assert recheck_resp.json()["verified"] is True


def test_approve_blocks_unresolved_validation_issues(sample_po_in_db):
    # Introduce an error: grand_total doesn't match subtotal + tax + shipping
    client.put(
        f"/api/purchase-orders/{sample_po_in_db}",
        json={"grand_total": 9999.0},
    )

    # Approve without force should fail
    approve_resp = client.post(f"/api/purchase-orders/{sample_po_in_db}/approve")
    assert approve_resp.status_code == 400
    assert "unresolved validation issues" in approve_resp.text.lower()


def test_export_po_csv(sample_po_in_db):
    # Export single PO
    resp = client.get(f"/api/purchase-orders/{sample_po_in_db}/export-csv")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert "PO Number,Status,Buyer,Vendor" in resp.text
    assert "Metro Builders" in resp.text
    assert "Fasteners Inc" in resp.text

    # Export bulk
    bulk_resp = client.get("/api/purchase-orders/export/csv?status=draft")
    assert bulk_resp.status_code == 200
    assert bulk_resp.headers["content-type"].startswith("text/csv")



def test_export_po_csv_formula_injection_prevention(sample_po_in_db):
    """Ensure CSV cells starting with '=', '+', '-', '@', tab are escaped to prevent formula injection."""
    # Update PO with dangerous formula injection strings
    malicious_update = {
        "vendor_name": "=cmd|' /C calc'!A0",
        "buyer_name": "@AdminCorp",
        "line_items": [
            {
                "line_number": 1,
                "sku": "+DANGEROUS-SKU",
                "description": "-Formula Description",
                "quantity": 1.0,
                "unit": "each",
                "unit_price": 50.0,
                "line_total": 50.0,
            }
        ],
        "subtotal": 50.0,
        "tax": 0.0,
        "shipping": 0.0,
        "discount": 0.0,
        "grand_total": 50.0,
    }
    update_resp = client.put(f"/api/purchase-orders/{sample_po_in_db}", json=malicious_update)
    assert update_resp.status_code == 200

    csv_resp = client.get(f"/api/purchase-orders/{sample_po_in_db}/export-csv")
    assert csv_resp.status_code == 200
    csv_text = csv_resp.text

    # Verify that dangerous formula prefixes are escaped with a leading single quote
    assert "'=cmd|' /C calc'!A0" in csv_text
    assert "'@AdminCorp" in csv_text
    assert "'+DANGEROUS-SKU" in csv_text
    assert "'-Formula Description" in csv_text


def test_update_purchase_order_error_leakage_prevention(sample_po_in_db):
    """Internal server errors during PO updates must return generic messages without leaking raw exception details."""
    from unittest.mock import patch
    from sqlalchemy.orm import Session as OrmSession

    secret_raw_exception = "FATAL: relation \"internal_secret_table\" does not exist"
    with patch.object(OrmSession, "commit", side_effect=Exception(secret_raw_exception)):
        resp = client.put(
            f"/api/purchase-orders/{sample_po_in_db}",
            json={"payment_terms": "Net 60"},
        )
        assert resp.status_code == 500
        detail = resp.json()["detail"]
        assert secret_raw_exception not in detail
        assert detail == "Failed to update purchase order due to an internal server error."


