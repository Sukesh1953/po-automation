
import uuid

from sqlalchemy import Column, DateTime, Integer, String, Uuid, func
from sqlalchemy.orm import relationship

from backend.app.db.session import Base


class DocumentUpload(Base):
    __tablename__ = "document_uploads"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)

    original_filename = Column(String(255), nullable=False)
    storage_key = Column(String(100), nullable=False, unique=True)
    content_type = Column(String(100), nullable=False, default="application/pdf")
    file_size = Column(Integer, nullable=False)
    sha256_checksum = Column(String(64), nullable=False)

    status = Column(String(30), nullable=False, default="uploaded")

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    purchase_order = relationship(
        "PurchaseOrder",
        back_populates="document_upload",
        uselist=False,
    )