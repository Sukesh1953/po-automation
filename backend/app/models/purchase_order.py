import uuid
from sqlalchemy import Column, String, Uuid
from backend.app.db.session import Base


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    po_number = Column(String(100), nullable=False)
    customer_name = Column(String(255), nullable=False)
    status = Column(String(50), nullable=False, default="pending")
