import csv
import io
import logging
import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.models.customer import Customer
from backend.app.models.order_line import OrderLine
from backend.app.models.purchase_order import PurchaseOrder
from backend.app.models.vendor import Vendor
from backend.app.services.po_persistence import to_date, to_decimal
from backend.app.services.po_validator import validate_purchase_order

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/purchase-orders", tags=["purchase-orders"])


def sanitize_csv_value(value: Any, is_numeric: bool = False) -> str:
    """Sanitize CSV cell content to prevent spreadsheet formula injection (CWE-1236).

    If a text value starts with '=', '+', '-', '@', tab, or carriage return,
    prefix it with a single quote to instruct spreadsheet engines (Excel, Calc, Sheets)
    to treat it as plain text rather than an executable formula.
    """
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    if is_numeric:
        return text
    if text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


class OrderLinePayload(BaseModel):
    id: uuid.UUID | None = None
    line_number: int | None = None
    sku: str | None = None
    description: str
    quantity: Decimal
    unit: str | None = "each"
    unit_price: Decimal
    line_total: Decimal


class PurchaseOrderUpdatePayload(BaseModel):
    po_number: str | None = None
    vendor_name: str | None = None
    buyer_name: str | None = None
    po_date: str | None = None
    delivery_date: str | None = None
    currency: str | None = None
    payment_terms: str | None = None
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    shipping: Decimal | None = None
    discount: Decimal | None = None
    grand_total: Decimal | None = None
    line_items: list[OrderLinePayload] | None = None


def serialize_purchase_order(po: PurchaseOrder) -> dict[str, Any]:
    # Run business validator to get current live issues
    validation_input = {
        "purchase_order_number": po.po_number,
        "buyer": po.customer.name if po.customer else None,
        "vendor": po.vendor.name if po.vendor else None,
        "order_date": po.po_date.isoformat() if po.po_date else None,
        "delivery_date": (
            po.requested_delivery_date.isoformat()
            if po.requested_delivery_date
            else None
        ),
        "currency": po.currency,
        "payment_terms": po.payment_terms,
        "subtotal": po.subtotal,
        "tax": po.tax_amount,
        "shipping": po.shipping_amount,
        "discount": po.discount_amount,
        "grand_total": po.grand_total,
        "line_items": [
            {
                "sku": line.sku,
                "description": line.description,
                "quantity": line.quantity,
                "unit_price": line.unit_price,
                "line_total": line.line_total,
            }
            for line in po.order_lines
        ],
    }
    issues = validate_purchase_order(validation_input)

    return {
        "id": str(po.id),
        "po_number": po.po_number,
        "upload_id": str(po.upload_id) if po.upload_id else None,
        "vendor": {
            "id": str(po.vendor.id) if po.vendor else None,
            "name": po.vendor.name if po.vendor else "",
            "email": po.vendor.email if po.vendor else None,
        },
        "customer": {
            "id": str(po.customer.id) if po.customer else None,
            "name": po.customer.name if po.customer else "",
            "email": po.customer.email if po.customer else None,
        },
        "po_date": po.po_date.isoformat() if po.po_date else None,
        "requested_delivery_date": (
            po.requested_delivery_date.isoformat()
            if po.requested_delivery_date
            else None
        ),
        "currency": po.currency,
        "payment_terms": po.payment_terms,
        "shipping_terms": po.shipping_terms,
        "subtotal": float(po.subtotal),
        "tax_amount": float(po.tax_amount),
        "shipping_amount": float(po.shipping_amount),
        "discount_amount": float(po.discount_amount),
        "grand_total": float(po.grand_total),
        "status": po.status,
        "verified": po.status == "approved",
        "created_at": po.created_at.isoformat() if po.created_at else None,
        "validation_issues": issues,
        "validation_status": "passed_checks" if not issues else "need_review",
        "line_items": [
            {
                "id": str(line.id),
                "line_number": line.line_number,
                "sku": line.sku,
                "description": line.description,
                "quantity": float(line.quantity),
                "unit": line.unit,
                "unit_price": float(line.unit_price),
                "discount_amount": float(line.discount_amount),
                "tax_amount": float(line.tax_amount),
                "line_total": float(line.line_total),
            }
            for line in po.order_lines
        ],
    }


@router.get("")
def list_purchase_orders(
    status: str | None = Query(None, description="Filter by status, e.g. draft, approved"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """List purchase orders with summary information."""
    query = db.query(PurchaseOrder)
    if status:
        query = query.filter(PurchaseOrder.status == status)
    
    orders = query.order_by(PurchaseOrder.created_at.desc()).limit(limit).all()
    return [serialize_purchase_order(order) for order in orders]


@router.get("/{po_id}")
def get_purchase_order(
    po_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """Get full details of a specific purchase order."""
    po = db.get(PurchaseOrder, po_id)
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found.")
    return serialize_purchase_order(po)


@router.put("/{po_id}")
def update_purchase_order(
    po_id: uuid.UUID,
    payload: PurchaseOrderUpdatePayload,
    db: Session = Depends(get_db),
):
    """Update purchase-order header and line-item details."""
    po = db.get(PurchaseOrder, po_id)
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found.")

    try:
        if payload.po_number is not None and payload.po_number.strip():
            po.po_number = payload.po_number.strip()

        if payload.vendor_name is not None and payload.vendor_name.strip():
            vendor_name = payload.vendor_name.strip()
            vendor = db.query(Vendor).filter(Vendor.name == vendor_name).first()
            if not vendor:
                vendor = Vendor(name=vendor_name)
                db.add(vendor)
                db.flush()
            po.vendor_id = vendor.id

        if payload.buyer_name is not None and payload.buyer_name.strip():
            buyer_name = payload.buyer_name.strip()
            customer = db.query(Customer).filter(Customer.name == buyer_name).first()
            if not customer:
                customer = Customer(name=buyer_name)
                db.add(customer)
                db.flush()
            po.customer_id = customer.id

        if payload.po_date is not None:
            po.po_date = to_date(payload.po_date)

        if payload.delivery_date is not None:
            po.requested_delivery_date = to_date(payload.delivery_date)

        if payload.currency is not None:
            po.currency = payload.currency.strip().upper()[:3]

        if payload.payment_terms is not None:
            po.payment_terms = payload.payment_terms.strip()

        if payload.subtotal is not None:
            po.subtotal = payload.subtotal

        if payload.tax is not None:
            po.tax_amount = payload.tax

        if payload.shipping is not None:
            po.shipping_amount = payload.shipping

        if payload.discount is not None:
            po.discount_amount = payload.discount

        if payload.grand_total is not None:
            po.grand_total = payload.grand_total

        if payload.line_items is not None:
            # Replace existing line items with updated list
            po.order_lines.clear()
            db.flush()
            for idx, item in enumerate(payload.line_items, start=1):
                line = OrderLine(
                    purchase_order_id=po.id,
                    line_number=item.line_number or idx,
                    sku=item.sku.strip() if item.sku else None,
                    description=item.description.strip(),
                    quantity=item.quantity,
                    unit=item.unit or "each",
                    unit_price=item.unit_price,
                    discount_amount=Decimal("0.0000"),
                    tax_amount=Decimal("0.0000"),
                    line_total=item.line_total,
                )
                po.order_lines.append(line)

        db.commit()
        db.refresh(po)
        return serialize_purchase_order(po)

    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to update purchase order %s", po_id)
        raise HTTPException(
            status_code=500,
            detail="Failed to update purchase order due to an internal server error.",
        ) from exc


@router.post("/{po_id}/approve")
def approve_purchase_order(
    po_id: uuid.UUID,
    force: bool = Query(False, description="Force approval even if validation issues exist"),
    db: Session = Depends(get_db),
):
    """Explicit human approval of a purchase order."""
    po = db.get(PurchaseOrder, po_id)
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found.")

    serialized = serialize_purchase_order(po)
    issues = serialized["validation_issues"]

    if issues and not force:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Cannot approve purchase order with unresolved validation issues.",
                "issues": issues,
            },
        )

    po.status = "approved"
    db.commit()
    db.refresh(po)

    result = serialize_purchase_order(po)
    result["verified"] = True
    result["message"] = "Purchase order has been explicitly approved."
    return result


def generate_po_csv(orders: list[PurchaseOrder]) -> str:
    """Generate CSV string from a list of purchase orders and their line items, sanitized against formula injection."""
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "PO Number",
        "Status",
        "Buyer",
        "Vendor",
        "Order Date",
        "Delivery Date",
        "Currency",
        "Line Number",
        "SKU",
        "Description",
        "Quantity",
        "Unit",
        "Unit Price",
        "Line Total",
        "Subtotal",
        "Tax",
        "Shipping",
        "Grand Total",
    ])

    for po in orders:
        buyer_name = po.customer.name if po.customer else ""
        vendor_name = po.vendor.name if po.vendor else ""
        po_date_str = po.po_date.isoformat() if po.po_date else ""
        delivery_date_str = (
            po.requested_delivery_date.isoformat()
            if po.requested_delivery_date
            else ""
        )

        if not po.order_lines:
            writer.writerow([
                sanitize_csv_value(po.po_number),
                sanitize_csv_value(po.status),
                sanitize_csv_value(buyer_name),
                sanitize_csv_value(vendor_name),
                sanitize_csv_value(po_date_str),
                sanitize_csv_value(delivery_date_str),
                sanitize_csv_value(po.currency),
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                sanitize_csv_value(str(po.subtotal), is_numeric=True),
                sanitize_csv_value(str(po.tax_amount), is_numeric=True),
                sanitize_csv_value(str(po.shipping_amount), is_numeric=True),
                sanitize_csv_value(str(po.grand_total), is_numeric=True),
            ])
        else:
            for line in po.order_lines:
                writer.writerow([
                    sanitize_csv_value(po.po_number),
                    sanitize_csv_value(po.status),
                    sanitize_csv_value(buyer_name),
                    sanitize_csv_value(vendor_name),
                    sanitize_csv_value(po_date_str),
                    sanitize_csv_value(delivery_date_str),
                    sanitize_csv_value(po.currency),
                    line.line_number,
                    sanitize_csv_value(line.sku or ""),
                    sanitize_csv_value(line.description),
                    sanitize_csv_value(str(line.quantity), is_numeric=True),
                    sanitize_csv_value(line.unit or ""),
                    sanitize_csv_value(str(line.unit_price), is_numeric=True),
                    sanitize_csv_value(str(line.line_total), is_numeric=True),
                    sanitize_csv_value(str(po.subtotal), is_numeric=True),
                    sanitize_csv_value(str(po.tax_amount), is_numeric=True),
                    sanitize_csv_value(str(po.shipping_amount), is_numeric=True),
                    sanitize_csv_value(str(po.grand_total), is_numeric=True),
                ])

    return output.getvalue()


@router.get("/{po_id}/export-csv")
def export_single_purchase_order_csv(
    po_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """Export a single purchase order and its line items as CSV."""
    po = db.get(PurchaseOrder, po_id)
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found.")

    csv_data = generate_po_csv([po])
    filename = f"po_{po.po_number}.csv"
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/export/csv")
def export_purchase_orders_csv(
    status: str | None = Query("approved", description="Filter by status (default: approved)"),
    db: Session = Depends(get_db),
):
    """Export purchase orders and their line items as CSV."""
    query = db.query(PurchaseOrder)
    if status:
        query = query.filter(PurchaseOrder.status == status)

    orders = query.order_by(PurchaseOrder.created_at.desc()).all()
    csv_data = generate_po_csv(orders)
    filename = f"purchase_orders_{status or 'all'}.csv"
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
