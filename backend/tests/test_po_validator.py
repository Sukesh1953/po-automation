
from copy import deepcopy
from decimal import Decimal

from backend.app.services.po_field_extractor import extract_purchase_order
from backend.app.services.po_validator import validate_purchase_order


SAMPLE_TEXT = """
Buyer: Harbor City Manufacturing
Vendor: Summit Wholesale Distributors
PO Number: HCM-PO-2026-1187
Order Date: October 10, 2026
Delivery Date: October 24, 2026
Currency: USD
Payment Terms: Net 30
WH-4520 Industrial storage bins 20 $18.50 $370.00
PK-1108 Protective packaging rolls 12 $24.00 $288.00
GL-2040 Safety gloves, case of 100 5 $32.00 $160.00
Subtotal: $818.00
Tax: $65.44
Shipping: $25.00
Grand Total: $908.44
"""


def test_valid_purchase_order_has_no_issues():
    purchase_order = extract_purchase_order(SAMPLE_TEXT)

    assert validate_purchase_order(purchase_order) == []


def test_invalid_line_total_is_detected():
    purchase_order = extract_purchase_order(SAMPLE_TEXT)
    purchase_order["line_items"][0]["line_total"] = Decimal("999.00")

    issues = validate_purchase_order(purchase_order)

    assert any("Line 1: line total" in issue for issue in issues)
    assert any("Subtotal does not match" in issue for issue in issues)


def test_missing_vendor_is_detected():
    purchase_order = extract_purchase_order(SAMPLE_TEXT)
    purchase_order["vendor"] = None

    issues = validate_purchase_order(purchase_order)

    assert "Missing required field: vendor" in issues


def test_incorrect_grand_total_is_detected():
    purchase_order = extract_purchase_order(SAMPLE_TEXT)
    purchase_order["grand_total"] = Decimal("1000.00")

    issues = validate_purchase_order(purchase_order)

    assert any("Grand total does not match" in issue for issue in issues)


def test_empty_purchase_order_is_flagged():
    issues = validate_purchase_order({})

    assert any("Missing required field" in issue for issue in issues)
    assert "No line items were extracted." in issues

def test_valid_discount_is_subtracted_from_grand_total():
    purchase_order = extract_purchase_order(SAMPLE_TEXT)
    purchase_order["discount"] = Decimal("25.00")
    purchase_order["grand_total"] = Decimal("883.44")

    assert validate_purchase_order(purchase_order) == []


def test_negative_discount_is_rejected():
    purchase_order = extract_purchase_order(SAMPLE_TEXT)
    purchase_order["discount"] = Decimal("-25.00")

    issues = validate_purchase_order(purchase_order)

    assert "Discount is invalid or negative." in issues