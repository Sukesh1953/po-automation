
from decimal import Decimal

from backend.app.services.po_field_extractor import extract_purchase_order


SAMPLE_PO_TEXT = """
PURCHASE ORDER
Buyer: Harbor City Manufacturing
Vendor: Summit Wholesale Distributors
PO Number: HCM-PO-2026-1187
Order Date: October 10, 2026
Delivery Date: October 24, 2026
Currency: USD
Payment Terms: Net 30
SKU                        Description                   Quantity           Unit Price        Total
WH-4520              Industrial storage bins                         20             $18.50     $370.00
PK-1108             Protective packaging rolls                         12             $24.00     $288.00
GL-2040              Safety gloves, case of 100                           5             $32.00     $160.00
Subtotal: $818.00
Tax: $65.44
Shipping: $25.00
Grand Total: $908.44
"""


def test_extract_purchase_order_fields():
    result = extract_purchase_order(SAMPLE_PO_TEXT)

    assert result["purchase_order_number"] == "HCM-PO-2026-1187"
    assert result["buyer"] == "Harbor City Manufacturing"
    assert result["vendor"] == "Summit Wholesale Distributors"
    assert result["order_date"] == "2026-10-10"
    assert result["delivery_date"] == "2026-10-24"
    assert result["currency"] == "USD"
    assert result["payment_terms"] == "Net 30"
    assert result["subtotal"] == Decimal("818.00")
    assert result["tax"] == Decimal("65.44")
    assert result["shipping"] == Decimal("25.00")
    assert result["grand_total"] == Decimal("908.44")
    assert result["verified"] is False


def test_extract_purchase_order_line_items():
    result = extract_purchase_order(SAMPLE_PO_TEXT)
    items = result["line_items"]

    assert len(items) == 3
    assert items[0]["sku"] == "WH-4520"
    assert items[0]["description"] == "Industrial storage bins"
    assert items[0]["quantity"] == Decimal("20")
    assert items[0]["unit_price"] == Decimal("18.50")
    assert items[0]["line_total"] == Decimal("370.00")


def test_missing_fields_return_none():
    result = extract_purchase_order("This document contains no PO fields.")

    assert result["purchase_order_number"] is None
    assert result["vendor"] is None
    assert result["grand_total"] is None
    assert result["line_items"] == []
    assert result["verified"] is False