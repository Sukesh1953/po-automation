
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import text

from backend.app.db.session import engine, SessionLocal
from backend.app.models.customer import Customer
from backend.app.models.order_line import OrderLine
from backend.app.models.purchase_order import PurchaseOrder
from backend.app.models.vendor import Vendor


def test_database_connection():
    """Verify that the application can connect to PostgreSQL."""
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1"))
        assert result.scalar() == 1


def test_purchase_order_lifecycle():
    """Verify vendor, customer, purchase order, and line relationships."""
    db = SessionLocal()

    vendor = Vendor(
        name="Summit Wholesale Distributors",
        email="orders@summit.example",
    )
    customer = Customer(
        name="Acme Industrial Supplies",
        email="purchasing@acme.example",
    )

    try:
        db.add_all([vendor, customer])
        db.flush()

        po = PurchaseOrder(
            id=uuid.uuid4(),
            po_number="PO-TEST-001",
            vendor_id=vendor.id,
            customer_id=customer.id,
            currency="USD",
            status="draft",
            subtotal=Decimal("100.0000"),
            tax_amount=Decimal("10.0000"),
            shipping_amount=Decimal("5.0000"),
            discount_amount=Decimal("0.0000"),
            grand_total=Decimal("115.0000"),
        )

        po.order_lines.append(
            OrderLine(
                line_number=1,
                sku="TEST-001",
                description="Industrial component",
                quantity=Decimal("2.0000"),
                unit="each",
                unit_price=Decimal("50.0000"),
                discount_amount=Decimal("0.0000"),
                tax_amount=Decimal("10.0000"),
                line_total=Decimal("110.0000"),
            )
        )

        db.add(po)
        db.commit()

        queried = (
            db.query(PurchaseOrder)
            .filter(PurchaseOrder.id == po.id)
            .one()
        )

        assert queried.po_number == "PO-TEST-001"
        assert queried.vendor.name == "Summit Wholesale Distributors"
        assert queried.customer.name == "Acme Industrial Supplies"
        assert len(queried.order_lines) == 1
        assert queried.order_lines[0].sku == "TEST-001"
        assert queried.order_lines[0].quantity == Decimal("2.0000")
        assert queried.grand_total == Decimal("115.0000")

    finally:
        # Delete the order first so its dependent line is removed too.
        if po_id := locals().get("po"):
            db.delete(po_id)
        db.commit()

        if vendor in db:
            db.delete(vendor)
        if customer in db:
            db.delete(customer)
        db.commit()
        db.close()