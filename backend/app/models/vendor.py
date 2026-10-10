
import uuid

from sqlalchemy import Column, String, Uuid
from sqlalchemy.orm import relationship

from backend.app.db.session import Base


class Vendor(Base):
    __tablename__ = "vendors"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False, index=True)
    address = Column(String(500), nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    country = Column(String(100), nullable=True)
    postal_code = Column(String(20), nullable=True)
    email = Column(String(255), nullable=True)
    phone = Column(String(50), nullable=True)

    purchase_orders = relationship(
        "PurchaseOrder",
        back_populates="vendor",
    )