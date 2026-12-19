
import uuid
from decimal import Decimal

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Uuid,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import relationship

from backend.app.db.session import Base


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    __table_args__ = (
        UniqueConstraint(
            "customer_id",
            "po_number",
            name="uq_purchase_order_customer_number",
        ),
    )

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    po_number = Column(String(100), nullable=False, index=True)

    vendor_id = Column(
        Uuid,
        ForeignKey("vendors.id", ondelete="RESTRICT"),
        nullable=False,
    )
    customer_id = Column(
        Uuid,
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    upload_id = Column(
        Uuid,
        ForeignKey("document_uploads.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )

    po_date = Column(Date, nullable=True)
    requested_delivery_date = Column(Date, nullable=True)
    expected_delivery_date = Column(Date, nullable=True)

    currency = Column(String(3), nullable=False, default="USD")
    payment_terms = Column(String(100), nullable=True)
    shipping_terms = Column(String(100), nullable=True)

    subtotal = Column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )
    tax_amount = Column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )
    shipping_amount = Column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )
    discount_amount = Column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )
    grand_total = Column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )

    status = Column(String(50), nullable=False, default="draft")
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    vendor = relationship(
        "Vendor",
        back_populates="purchase_orders",
    )
    customer = relationship(
        "Customer",
        back_populates="purchase_orders",
    )
    order_lines = relationship(
        "OrderLine",
        back_populates="purchase_order",
        cascade="all, delete-orphan",
        order_by="OrderLine.line_number",
    )
    document_upload = relationship(
        "DocumentUpload",
        back_populates="purchase_order",
    )
