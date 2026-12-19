import datetime
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models.customer import Customer
from backend.app.models.document_upload import DocumentUpload
from backend.app.models.order_line import OrderLine
from backend.app.models.purchase_order import PurchaseOrder
from backend.app.models.vendor import Vendor


def to_date(value: Any) -> datetime.date | None:
    if not value:
        return None
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, datetime.datetime):
        return value.date()
    try:
        return datetime.date.fromisoformat(str(value).strip())
    except (ValueError, TypeError):
        return None


def to_decimal(value: Any, default: Decimal = Decimal("0.0000")) -> Decimal:
    if value is None:
        return default
    try:
        return Decimal(str(value))
    except Exception:
        return default


def persist_purchase_order(
    db: Session,
    upload: DocumentUpload,
    extracted_data: dict,
) -> PurchaseOrder:
    """Persist extracted purchase order and its line items inside a database transaction."""
    # Check if upload was already processed
    if upload.status == "processed" or upload.purchase_order is not None:
        raise HTTPException(
            status_code=409,
            detail="Document has already been processed.",
        )

    po_number = (extracted_data.get("purchase_order_number") or "").strip()
    vendor_name = (extracted_data.get("vendor") or "").strip()
    buyer_name = (extracted_data.get("buyer") or "").strip()

    missing_fields = []
    if not po_number:
        missing_fields.append("purchase_order_number")
    if not vendor_name:
        missing_fields.append("vendor")
    if not buyer_name:
        missing_fields.append("buyer")

    if missing_fields:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot persist purchase order: missing required field(s): {', '.join(missing_fields)}.",
        )

    try:
        # Find or create Vendor
        vendor = db.query(Vendor).filter(Vendor.name == vendor_name).first()
        if not vendor:
            vendor = Vendor(name=vendor_name)
            db.add(vendor)
            db.flush()

        # Find or create Customer
        customer = db.query(Customer).filter(Customer.name == buyer_name).first()
        if not customer:
            customer = Customer(name=buyer_name)
            db.add(customer)
            db.flush()

        # Check for duplicate customer_id + po_number
        existing_po = (
            db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.customer_id == customer.id,
                PurchaseOrder.po_number == po_number,
            )
            .first()
        )
        if existing_po:
            raise HTTPException(
                status_code=409,
                detail=f"Purchase order '{po_number}' already exists for customer '{buyer_name}'.",
            )

        po = PurchaseOrder(
            po_number=po_number,
            vendor_id=vendor.id,
            customer_id=customer.id,
            upload_id=upload.id,
            po_date=to_date(extracted_data.get("order_date")),
            requested_delivery_date=to_date(extracted_data.get("delivery_date")),
            currency=(extracted_data.get("currency") or "USD")[:3],
            payment_terms=extracted_data.get("payment_terms"),
            subtotal=to_decimal(extracted_data.get("subtotal")),
            tax_amount=to_decimal(extracted_data.get("tax")),
            shipping_amount=to_decimal(extracted_data.get("shipping")),
            discount_amount=to_decimal(extracted_data.get("discount")),
            grand_total=to_decimal(extracted_data.get("grand_total")),
            status="draft",
        )
        db.add(po)
        db.flush()

        raw_lines = extracted_data.get("line_items") or []
        for idx, line in enumerate(raw_lines, start=1):
            order_line = OrderLine(
                purchase_order_id=po.id,
                line_number=idx,
                sku=line.get("sku"),
                description=(line.get("description") or f"Line {idx}").strip(),
                quantity=to_decimal(line.get("quantity"), default=Decimal("1.0000")),
                unit=line.get("unit") or "each",
                unit_price=to_decimal(line.get("unit_price")),
                discount_amount=to_decimal(line.get("discount_amount")),
                tax_amount=to_decimal(line.get("tax_amount")),
                line_total=to_decimal(line.get("line_total")),
            )
            po.order_lines.append(order_line)

        upload.status = "processed"

        db.commit()
        db.refresh(po)
        return po

    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Database integrity conflict while saving purchase order.",
        ) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Database error while saving purchase order.",
        ) from exc
