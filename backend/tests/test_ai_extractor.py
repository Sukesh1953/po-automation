import json
from decimal import Decimal
from unittest.mock import patch

import httpx
import pytest

from backend.app.core.config import settings
from backend.app.services.ai_extractor import (
    ExtractedPurchaseOrderSchema,
    extract_purchase_order_hybrid,
    extract_purchase_order_with_ai,
)
from backend.app.services.po_validator import validate_purchase_order


SAMPLE_TEXT = """
PURCHASE ORDER
Buyer: Apex Logistics Inc
Vendor: Premier Supply Corp
PO Number: APX-PO-9921
Order Date: October 11, 2026
Delivery Date: October 28, 2026
Currency: USD
Payment Terms: Net 30
SKU         Description             Quantity  Unit Price  Total
AP-01       Hydraulic Pump                 1     $500.00  $500.00
AP-02       Seal Kit                       4      $25.00  $100.00
Subtotal: $600.00
Tax: $48.00
Shipping: $35.00
Grand Total: $683.00
"""


def test_schema_enforces_unverified_even_if_ai_returns_true():
    """Rule 9: An AI model must never be able to approve or verify a purchase order."""
    raw_ai_output = {
        "purchase_order_number": "PO-1234",
        "buyer": "Acme Corp",
        "vendor": "Supplier Inc",
        "order_date": "2026-10-10",
        "currency": "USD",
        "verified": True,  # Model tries to set verified to True
        "subtotal": "100.00",
        "tax": "10.00",
        "shipping": "5.00",
        "grand_total": "115.00",
        "line_items": [
            {
                "sku": "A1",
                "description": "Item 1",
                "quantity": "2",
                "unit_price": "50.00",
                "line_total": "100.00",
            }
        ],
    }

    schema = ExtractedPurchaseOrderSchema.model_validate(raw_ai_output)
    data = schema.model_dump()
    assert data["verified"] is False
    assert data["subtotal"] == Decimal("100.00")
    assert data["line_items"][0]["quantity"] == Decimal("2.0000")


def test_hybrid_fallback_to_regex_when_ai_disabled(monkeypatch):
    """When LLM_EXTRACTION_ENABLED is False, extract_purchase_order_hybrid falls back to regex."""
    monkeypatch.setattr(settings, "LLM_EXTRACTION_ENABLED", False)

    data, method = extract_purchase_order_hybrid(SAMPLE_TEXT)
    assert method == "regex"
    assert data["purchase_order_number"] == "APX-PO-9921"
    assert data["vendor"] == "Premier Supply Corp"
    assert data["verified"] is False

    # Validations run on result
    issues = validate_purchase_order(data)
    assert issues == []


def test_ai_extraction_with_mock_provider(monkeypatch):
    """When LLM_EXTRACTION_ENABLED is True and provider is mock, AI extraction succeeds."""
    monkeypatch.setattr(settings, "LLM_EXTRACTION_ENABLED", True)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "mock")

    data, method = extract_purchase_order_hybrid(SAMPLE_TEXT)
    assert method == "ai"
    assert data["purchase_order_number"] == "APX-PO-9921"
    assert data["buyer"] == "Apex Logistics Inc"
    assert data["verified"] is False

    issues = validate_purchase_order(data)
    assert issues == []


def test_ai_graceful_fallback_on_provider_http_failure(monkeypatch):
    """If external AI provider returns 500 or network timeout, gracefully falls back to regex."""
    monkeypatch.setattr(settings, "LLM_EXTRACTION_ENABLED", True)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(settings, "LLM_API_KEY", "sk-test-fake-key")

    # Simulate network failure on httpx.Client.post
    with patch("httpx.Client.post", side_effect=httpx.ConnectTimeout("Connection timed out")):
        data, method = extract_purchase_order_hybrid(SAMPLE_TEXT)
        assert method == "regex"
        assert data["purchase_order_number"] == "APX-PO-9921"
        assert data["verified"] is False


def test_ai_graceful_fallback_on_malformed_json_response(monkeypatch):
    """If AI provider returns non-JSON or malformed payload, gracefully falls back to regex."""
    monkeypatch.setattr(settings, "LLM_EXTRACTION_ENABLED", True)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(settings, "LLM_API_KEY", "sk-test-fake-key")

    mock_resp = httpx.Response(
        status_code=200,
        content=json.dumps({"choices": [{"message": {"content": "This is not valid json {"}}]}),
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
    )

    with patch("httpx.Client.post", return_value=mock_resp):
        data, method = extract_purchase_order_hybrid(SAMPLE_TEXT)
        assert method == "regex"
        assert data["purchase_order_number"] == "APX-PO-9921"
        assert data["verified"] is False
