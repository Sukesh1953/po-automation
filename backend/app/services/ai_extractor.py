import json
import logging
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from pydantic import BaseModel, Field, field_validator

from backend.app.core.config import settings
from backend.app.services.po_field_extractor import extract_purchase_order as regex_extract_purchase_order

logger = logging.getLogger(__name__)


class ExtractedLineItemSchema(BaseModel):
    sku: str | None = None
    description: str = Field(..., min_length=1)
    quantity: Decimal = Field(default=Decimal("1.0000"))
    unit: str | None = "each"
    unit_price: Decimal = Field(default=Decimal("0.0000"))
    line_total: Decimal = Field(default=Decimal("0.0000"))

    @field_validator("quantity", "unit_price", "line_total", mode="before")
    @classmethod
    def parse_numeric(cls, v: Any) -> Decimal:
        if v is None:
            return Decimal("0.0000")
        try:
            cleaned = str(v).replace("$", "").replace(",", "").strip()
            return Decimal(cleaned)
        except (InvalidOperation, ValueError):
            return Decimal("0.0000")


class ExtractedPurchaseOrderSchema(BaseModel):
    purchase_order_number: str | None = None
    buyer: str | None = None
    vendor: str | None = None
    order_date: str | None = None
    delivery_date: str | None = None
    currency: str = "USD"
    payment_terms: str | None = None
    line_items: list[ExtractedLineItemSchema] = []
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    shipping: Decimal | None = None
    discount: Decimal | None = None
    grand_total: Decimal | None = None
    verified: bool = False  # NEVER allowed to be True from AI

    @field_validator("subtotal", "tax", "shipping", "discount", "grand_total", mode="before")
    @classmethod
    def parse_money(cls, v: Any) -> Decimal | None:
        if v is None or v == "":
            return None
        try:
            cleaned = str(v).replace("$", "").replace(",", "").strip()
            return Decimal(cleaned)
        except (InvalidOperation, ValueError):
            return None

    @field_validator("verified")
    @classmethod
    def enforce_unverified(cls, v: Any) -> bool:
        # Business rule: Never let the LLM mark a PO as approved or verified.
        return False


AI_SYSTEM_PROMPT = """You are an accurate, deterministic invoice and purchase-order extraction engine for B2B distributors.
Extract purchase order details from the provided text into a valid JSON object matching the requested schema.

Schema requirements:
- purchase_order_number: string or null
- buyer: string (buyer or customer company name) or null
- vendor: string (supplier or vendor company name) or null
- order_date: ISO date YYYY-MM-DD or null
- delivery_date: ISO date YYYY-MM-DD or null
- currency: 3-letter currency code, e.g. "USD", "EUR"
- payment_terms: string or null
- line_items: array of objects with:
    - sku: string or null
    - description: string
    - quantity: number
    - unit: string (e.g. "each", "box", "case") or null
    - unit_price: number
    - line_total: number
- subtotal: number or null
- tax: number or null
- shipping: number or null
- discount: number or null
- grand_total: number or null

Rules:
1. Do not invent or hallucinate missing data. If a field is not present, use null.
2. Return ONLY raw JSON without markdown code fences or conversational text.
3. Keep verified strictly false.
"""


def call_mock_provider(text: str) -> dict | None:
    """Mock AI extraction for local testing without network calls."""
    # Run regex extractor and augment it as an AI provider response
    base = regex_extract_purchase_order(text)
    if not base.get("purchase_order_number") and "PURCHASE ORDER" not in text.upper():
        return None
    base["verified"] = False
    return base


def call_openai_provider(text: str) -> dict | None:
    """Call OpenAI or OpenAI-compatible endpoint with JSON structured output."""
    if not settings.LLM_API_KEY:
        logger.warning("AI extraction skipped: LLM_API_KEY is not configured.")
        return None

    base_url = (settings.LLM_BASE_URL or "https://api.openai.com/v1").rstrip("/")
    endpoint = f"{base_url}/chat/completions"

    payload = {
        "model": settings.LLM_MODEL,
        "messages": [
            {"role": "system", "content": AI_SYSTEM_PROMPT},
            {"role": "user", "content": f"Extract the purchase order from this document text:\n\n{text}"},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.0,
    }

    headers = {
        "Authorization": f"Bearer {settings.LLM_API_KEY}",
        "Content-Type": "application/json",
    }

    try:
        with httpx.Client(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
            resp = client.post(endpoint, json=payload, headers=headers)
            if resp.status_code != 200:
                logger.warning("AI provider responded with HTTP status %d", resp.status_code)
                return None
            data = resp.json()
            raw_content = data["choices"][0]["message"]["content"]
            parsed = json.loads(raw_content)
            return parsed
    except Exception as exc:
        logger.warning("AI extraction request failed: %s", type(exc).__name__)
        return None


def call_gemini_provider(text: str) -> dict | None:
    """Call Google Gemini REST endpoint with JSON output mode."""
    if not settings.LLM_API_KEY:
        logger.warning("AI extraction skipped: LLM_API_KEY is not configured.")
        return None

    model = settings.LLM_MODEL or "gemini-1.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={settings.LLM_API_KEY}"

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": AI_SYSTEM_PROMPT},
                    {"text": f"Document Text:\n{text}"},
                ]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.0,
        },
    }

    try:
        with httpx.Client(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
            resp = client.post(url, json=payload)
            if resp.status_code != 200:
                logger.warning("Gemini API responded with HTTP status %d", resp.status_code)
                return None
            data = resp.json()
            raw_content = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(raw_content)
    except Exception as exc:
        logger.warning("Gemini AI extraction request failed: %s", type(exc).__name__)
        return None


def extract_purchase_order_with_ai(text: str) -> dict | None:
    """Extract purchase-order fields using the configured AI provider, validated against Pydantic schema."""
    if not settings.LLM_EXTRACTION_ENABLED:
        return None

    provider = (settings.LLM_PROVIDER or "").lower()
    raw_dict = None

    if provider == "mock":
        raw_dict = call_mock_provider(text)
    elif provider in ("openai", "openai-compatible"):
        raw_dict = call_openai_provider(text)
    elif provider == "gemini":
        raw_dict = call_gemini_provider(text)
    else:
        logger.info("No AI provider active (LLM_PROVIDER='%s')", provider)
        return None

    if not raw_dict:
        return None

    try:
        # Validate through Pydantic schema
        validated = ExtractedPurchaseOrderSchema.model_validate(raw_dict)
        data = validated.model_dump()
        # Guarantee verified is always false
        data["verified"] = False
        return data
    except Exception as exc:
        logger.warning("Failed to validate AI extraction response against schema: %s", exc)
        return None


def extract_purchase_order_hybrid(text: str) -> tuple[dict, str]:
    """Extract purchase order using AI if enabled; fallback to deterministic regex."""
    if settings.LLM_EXTRACTION_ENABLED:
        ai_result = extract_purchase_order_with_ai(text)
        if ai_result and ai_result.get("purchase_order_number"):
            return ai_result, "ai"

    regex_result = regex_extract_purchase_order(text)
    return regex_result, "regex"
