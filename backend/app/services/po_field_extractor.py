
import re
from decimal import Decimal, InvalidOperation


def find_value(pattern: str, text: str) -> str | None:
    """Return the first captured value matching a pattern."""
    match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else None


def parse_decimal(value: str | None) -> Decimal | None:
    """Convert a monetary or numeric string to Decimal."""
    if not value:
        return None

    cleaned = value.replace(",", "").replace("$", "").strip()

    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def parse_date(value: str | None) -> str | None:
    """Convert dates like October 10, 2026 to ISO format."""
    if not value:
        return None

    from datetime import datetime

    for date_format in ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, date_format).date().isoformat()
        except ValueError:
            continue

    return None


def extract_line_items(text: str) -> list[dict]:
    """Extract line items from rows containing SKU, quantity, and prices."""
    pattern = re.compile(
        r"^\s*([A-Z0-9-]+)\s+"
        r"(.+?)\s+"
        r"(\d+(?:\.\d+)?)\s+"
        r"\$?([\d,]+\.\d{2})\s+"
        r"\$?([\d,]+\.\d{2})\s*$",
        re.MULTILINE,
    )

    items = []

    for match in pattern.finditer(text):
        sku, description, quantity, unit_price, line_total = match.groups()

        items.append(
            {
                "sku": sku,
                "description": description.strip(),
                "quantity": Decimal(quantity),
                "unit_price": parse_decimal(unit_price),
                "line_total": parse_decimal(line_total),
            }
        )

    return items


def extract_purchase_order(text: str) -> dict:
    """Extract common purchase-order fields from raw PDF text."""
    po_number = find_value(
        r"PO Number:\s*(.+)",
        text,
    )
    buyer = find_value(
        r"Buyer:\s*(.+)",
        text,
    )
    vendor = find_value(
        r"Vendor:\s*(.+)",
        text,
    )
    order_date_raw = find_value(
        r"Order Date:\s*(.+)",
        text,
    )
    delivery_date_raw = find_value(
        r"Delivery Date:\s*(.+)",
        text,
    )
    currency = find_value(
        r"Currency:\s*([A-Z]{3})",
        text,
    )
    payment_terms = find_value(
        r"Payment Terms:\s*(.+)",
        text,
    )

    return {
        "purchase_order_number": po_number,
        "buyer": buyer,
        "vendor": vendor,
        "order_date": parse_date(order_date_raw),
        "delivery_date": parse_date(delivery_date_raw),
        "currency": currency,
        "payment_terms": payment_terms,
        "line_items": extract_line_items(text),
        "subtotal": parse_decimal(
            find_value(r"Subtotal:\s*\$?([\d,]+\.\d{2})", text)
        ),
        "tax": parse_decimal(
            find_value(r"Tax:\s*\$?([\d,]+\.\d{2})", text)
        ),
        "shipping": parse_decimal(
            find_value(r"Shipping:\s*\$?([\d,]+\.\d{2})", text)
        ),
        "grand_total": parse_decimal(
            find_value(r"Grand Total:\s*\$?([\d,]+\.\d{2})", text)
        ),
        "verified": False,
    }