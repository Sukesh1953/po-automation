import uuid
import pytest
from sqlalchemy import text
from backend.app.db.session import engine, SessionLocal, init_db
from backend.app.models.purchase_order import PurchaseOrder


def test_database_connection():
    """Verify that the application can connect to PostgreSQL."""
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1"))
        assert result.scalar() == 1


def test_purchase_order_lifecycle():
    """Verify table creation, insertion, query, and cleanup of PurchaseOrder."""
    init_db()

    db = SessionLocal()
    test_po = PurchaseOrder(
        id=uuid.uuid4(),
        po_number="PO-TEST-001",
        customer_name="Acme Industrial Supplies",
        status="pending",
    )

    try:
        db.add(test_po)
        db.commit()

        queried = (
            db.query(PurchaseOrder)
            .filter(PurchaseOrder.id == test_po.id)
            .first()
        )
        assert queried is not None
        assert queried.po_number == "PO-TEST-001"
        assert queried.customer_name == "Acme Industrial Supplies"
        assert queried.status == "pending"

    finally:
        db.delete(test_po)
        db.commit()

        remaining = (
            db.query(PurchaseOrder)
            .filter(PurchaseOrder.id == test_po.id)
            .first()
        )
        assert remaining is None
        db.close()
