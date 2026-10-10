
import uuid
from decimal import Decimal

from sqlalchemy import (
    Column,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from backend.app.db.session import Base


class OrderLine(Base):
    __tablename__ = "order_lines"

    __table_args__ = (
        UniqueConstraint(
            "purchase_order_id",
            "line_number",
            name="uq_order_line_number",
        ),
    )

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)

    purchase_order_id = Column(
        Uuid,
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    line_number = Column(Integer, nullable=False)
    sku = Column(String(100), nullable=True)
    description = Column(Text, nullable=False)

    quantity = Column(
        Numeric(19, 4), nullable=False, default=Decimal("1.0000")
    )
    unit = Column(String(30), nullable=True)

    unit_price = Column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )
    discount_amount = Column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )
    tax_amount = Column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )
    line_total = Column(
        Numeric(19, 4), nullable=False, default=Decimal("0.0000")
    )

    purchase_order = relationship(
        "PurchaseOrder",
        back_populates="order_lines",
    )