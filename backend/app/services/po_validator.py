

from decimal import Decimal, InvalidOperation


def to_decimal(value) -> Decimal | None:
    """Convert a value to Decimal safely."""
    if value is None:
        return None

    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def validate_purchase_order(purchase_order: dict) -> list[str]:
    """Return a list of validation issues. An empty list means checks passed."""
    issues = []

    required_fields = [
        "purchase_order_number",
        "buyer",
        "vendor",
        "order_date",
        "currency",
    ]

    for field in required_fields:
        if not purchase_order.get(field):
            issues.append(f"Missing required field: {field}")

    line_items = purchase_order.get("line_items") or []

    if not line_items:
        issues.append("No line items were extracted.")

    # Calculate subtotal from all valid line items.
    calculated_subtotal = Decimal("0.00")

    for index, item in enumerate(line_items, start=1):
        quantity = to_decimal(item.get("quantity"))
        unit_price = to_decimal(item.get("unit_price"))
        line_total = to_decimal(item.get("line_total"))

        if quantity is None or quantity <= 0:
            issues.append(
                f"Line {index}: quantity must be a positive number."
            )

        if unit_price is None or unit_price < 0:
            issues.append(
                f"Line {index}: unit price must be zero or greater."
            )

        if line_total is None or line_total < 0:
            issues.append(
                f"Line {index}: line total must be zero or greater."
            )

        if (
            quantity is not None
            and unit_price is not None
            and line_total is not None
            and quantity > 0
            and unit_price >= 0
            and line_total >= 0
        ):
            expected_total = (quantity * unit_price).quantize(
                Decimal("0.01")
            )

            if abs(expected_total - line_total) > Decimal("0.01"):
                issues.append(
                    f"Line {index}: line total does not match "
                    "quantity multiplied by unit price."
                )

            calculated_subtotal += line_total

    # Read purchase order totals.
    subtotal = to_decimal(purchase_order.get("subtotal"))
    tax = to_decimal(purchase_order.get("tax"))
    shipping = to_decimal(purchase_order.get("shipping"))
    grand_total = to_decimal(purchase_order.get("grand_total"))

    # Discount is optional. Missing or None means zero.
    if (
        "discount" not in purchase_order
        or purchase_order.get("discount") is None
    ):
        discount = Decimal("0.00")
    else:
        discount = to_decimal(purchase_order.get("discount"))

    # Validate discount.
    if discount is None or discount < 0:
        issues.append("Discount is invalid or negative.")

    # Validate subtotal.
    if subtotal is None:
        issues.append("Subtotal is missing or invalid.")
    elif abs(calculated_subtotal - subtotal) > Decimal("0.01"):
        issues.append(
            "Subtotal does not match the sum of line-item totals."
        )

    # Validate tax.
    if tax is None or tax < 0:
        issues.append("Tax is missing, invalid, or negative.")

    # Validate shipping.
    if shipping is None or shipping < 0:
        issues.append("Shipping is missing, invalid, or negative.")

    # Validate grand total, including discount.
    if grand_total is None:
        issues.append("Grand total is missing or invalid.")
    elif (
        subtotal is not None
        and tax is not None
        and shipping is not None
        and discount is not None
        and tax >= 0
        and shipping >= 0
        and discount >= 0
    ):
        expected_grand_total = subtotal + tax + shipping - discount

        if abs(expected_grand_total - grand_total) > Decimal("0.01"):
            issues.append(
                "Grand total does not match subtotal plus tax and shipping minus discount."
            )

    return issues
