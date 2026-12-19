# Purchase Order (PO) Automation MVP

A reliable, client-testable Purchase Order (PO) Intake and Validation system built for small and medium-sized B2B distributors and wholesalers in the US and Europe.

The system replaces manual purchase-order data entry with automated ingestion, structured field and line-item extraction, deterministic financial validations, inline review/editing, and explicit human approval before downstream ERP export.

---

## Key Features

1. **Document Intake & Private Storage**
   - PDF upload with magic-byte (`%PDF-`) validation, 10 MiB upload limits, and empty-file rejection.
   - Files are stored with UUID-hashed keys in private local storage and are never exposed as public static files.
   - Filename sanitization protects against path-traversal attacks.

2. **Extraction Engine (Regex + Configurable AI)**
   - **Deterministic Regex Extractor:** Extracts PO number, vendor, buyer, order/delivery dates, currency, payment terms, and tabular line items with quantities, unit prices, and totals.
   - **Configurable AI Extractor:** Supports OpenAI (`gpt-4o-mini`), Google Gemini (`gemini-1.5-flash`), or custom OpenAI-compatible endpoints using existing `httpx` HTTP integration.
   - **Safe Data Flow:** Documents are never sent to external AI providers unless explicitly enabled via `LLM_EXTRACTION_ENABLED=true`.
   - **Automatic Fallback:** Provider timeouts or malformed responses gracefully fall back to the regex extractor.
   - **Rule 9 Enforced:** AI output is validated with Pydantic schemas and strictly prohibited from setting `verified: true` or approving orders.

3. **Deterministic Business Validations**
   - Required field checks: `purchase_order_number`, `buyer`, `vendor`, `order_date`, `currency`.
   - Line-item math validation: checks each line's `quantity * unit_price == line_total` within \$0.01 tolerance.
   - Subtotal validation: verifies `sum(line_totals) == subtotal`.
   - Tax and shipping validation: checks for negative or missing values.
   - Grand total check: verifies `subtotal + tax + shipping - discount == grand_total`.

4. **Database Persistence & Transactional Integrity**
   - PostgreSQL persistence with SQLAlchemy models and Alembic migrations.
   - Atomic database transactions ensure no orphaned records or partial line items remain on failure.
   - Automatic vendor and customer entity resolution / creation.
   - Accidental duplicate processing of the same upload is blocked with HTTP 409 Conflict.

5. **Client-Facing Web Interface**
   - Simple, responsive web interface served directly by FastAPI (no Node.js or build tools required).
   - Drag-and-drop PDF upload with real-time status indication.
   - Interactive review screen displaying extracted headers, line items, and totals.
   - Clear validation issue banners highlighting exact math discrepancies.
   - Inline line-item editor with auto-calculating totals, addition/removal of lines, and "Recalculate Subtotal" assistance.
   - Explicit human verification and approval button.
   - Saved purchase order history table with status filters (`Drafts`, `Approved`).
   - One-click CSV export for individual POs and bulk export of all approved orders.

---

## Project Structure

```
po-automation/
├── alembic/                      # Database migrations
│   └── versions/                 # Version scripts (including upload_id migration)
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── routes/
│   │   │       ├── uploads.py         # PDF upload, extraction, and file routes
│   │   │       └── purchase_orders.py # PO listing, update, approve, CSV export
│   │   ├── core/
│   │   │   ├── config.py              # Pydantic settings
│   │   │   └── security.py            # API key & Bearer token verification
│   │   ├── db/
│   │   │   └── session.py             # SQLAlchemy session and engine
│   │   ├── models/                    # Customer, Vendor, PurchaseOrder, OrderLine, DocumentUpload
│   │   ├── services/
│   │   │   ├── pdf_extractor.py       # pypdf text extraction
│   │   │   ├── po_field_extractor.py  # Regex pattern extractor
│   │   │   ├── po_validator.py        # Business validation rules
│   │   │   ├── po_persistence.py      # Transactional DB persistence service
│   │   │   └── ai_extractor.py        # LLM extractor with schema validation & fallback
│   │   └── main.py                    # FastAPI application and static mount
│   └── tests/                         # Automated test suite (42 passing tests)
├── frontend/                          # Client web interface
│   ├── index.html                     # Responsive single-page application
│   ├── styles.css                     # Accessible, clean styling
│   └── app.js                         # Upload, review, edit, approve, and export logic
├── samples/                           # Pilot trial sample PDFs
│   ├── sample_valid_po.pdf            # Clean standard PO
│   ├── sample_invalid_totals.pdf      # PO with calculation discrepancies
│   ├── sample_missing_fields.pdf      # PO missing required fields
│   └── sample_scanned_unreadable.pdf  # Image-only / un-OCRed PDF
├── scripts/
│   └── generate_samples.py            # Script to generate sample PDFs
├── storage/uploads/                   # Private upload file store
├── .env.example                       # Documented environment template
└── requirements.txt                   # Python dependencies
```

---

## Setup & Local Installation

### Prerequisites
- Python 3.11+
- PostgreSQL database running locally or in Docker

### 1. Clone & Setup Virtual Environment
```powershell
cd C:\Users\SwatiRP\Desktop\po-automation
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and configure your PostgreSQL database connection:
```ini
DATABASE_URL=postgresql+psycopg://postgres:your_password@localhost:5432/po_automation

# AI Extraction (optional, default: false)
LLM_EXTRACTION_ENABLED=false
LLM_PROVIDER=openai
LLM_API_KEY=your_key_here
LLM_MODEL=gpt-4o-mini

# Authentication (optional, default: false)
AUTH_ENABLED=false
AUTH_API_KEY=your_secure_api_key_here
```

### 3. Run Database Migrations
```powershell
.\.venv\Scripts\alembic.exe upgrade head
```

---

## Running the Application

Start the backend server (which also serves the web interface at the root URL):
```powershell
.\.venv\Scripts\uvicorn.exe backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

- **Web Interface:** [http://localhost:8000/](http://localhost:8000/)
- **Interactive API Documentation (Swagger):** [http://localhost:8000/docs](http://localhost:8000/docs)
- **Health Check:** [http://localhost:8000/health](http://localhost:8000/health)

---

## Running the Automated Tests

The test suite runs against the test database and mocks external services safely:
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

All 42 automated tests cover:
- Database connectivity, schemas, and cascading foreign keys (`test_database.py`)
- Health endpoint (`test_health.py`)
- PDF text extraction and non-text page handling (`test_pdf_extractor.py`)
- Regex PO field and line-item extraction (`test_po_field_extractor.py`)
- Business validations for missing fields, bad line totals, and grand total mismatch (`test_po_validator.py`)
- Upload validation: PDF signatures, empty files, size limits, path sanitization (`test_uploads.py`)
- Purchase order persistence, duplicate prevention, and transaction rollback (`test_po_persistence.py`)
- Purchase order listing, inline updates, human approval, and CSV exports (`test_purchase_orders.py`)
- AI structured extraction, schema enforcement, mock provider, and HTTP failure fallbacks (`test_ai_extractor.py`)
- Security API key verification and secure file streaming (`test_security_and_reliability.py`)
- Frontend static asset serving (`test_frontend_serve.py`)
- Supervised pilot end-to-end trial workflow with sample documents (`test_pilot_workflow.py`)

---

## Supervised Pilot Trial Workflow

A distributor trial can be conducted end-to-end using the included sample documents:

1. **Open the web application:** Navigate to `http://localhost:8000/` in any modern browser.
2. **Upload a Purchase Order:**
   - Drop `samples/sample_valid_po.pdf` into the upload zone.
   - The document uploads, extracts data, runs business validations, and loads the review interface.
3. **Inspect Business Validations:**
   - For `sample_valid_po.pdf`, see the green banner: *"All Deterministic Business Validations Passed"*.
   - To test validation flagging, upload `samples/sample_invalid_totals.pdf`. Notice the red alert:
     - *"Line 2: line total does not match quantity multiplied by unit price"*
     - *"Subtotal does not match the sum of line-item totals"*
     - *"Grand total does not match subtotal plus tax and shipping"*
4. **Edit & Correct Values:**
   - Adjust quantities, unit prices, or dates directly in the review form.
   - Click *"Recalculate Subtotal from Lines"* to align financial totals.
   - Click *"Save Changes"* to persist corrections.
5. **Human Approval:**
   - Unapproved orders remain `status: draft` and `verified: false`.
   - Click *"Approve Purchase Order"* and confirm the verification dialog.
   - Status updates to `APPROVED` and `VERIFIED: TRUE`.
6. **Export Order:**
   - Click *"Download CSV"* on the approved order, or *"Export Approved Orders (CSV)"* in the header.
   - The generated CSV file imports cleanly into distributor ERPs / accounting software.
7. **Retrieve History:**
   - Switch to the *"Saved Orders"* tab to review previously processed purchase orders and filter by status.

---

## Security & Reliability Architecture

- **Private Storage & File Access:** Uploaded files are renamed with a UUID (`<uuid>.pdf`) and placed in `storage/uploads/`. Path traversal sequences (`../`) in uploaded filenames are stripped to the basename. Files are never mounted as public static assets; they can only be downloaded via the authenticated endpoint `/api/uploads/{upload_id}/file`.
- **Data Privacy & Local-First Processing:** External LLM calls are disabled by default (`LLM_EXTRACTION_ENABLED=false`). Sensitive client purchase orders are processed strictly locally using regular expressions and are never transmitted to external APIs unless an operator explicitly enables LLM integration.
- **Shared API-Key Authentication:** When `AUTH_ENABLED=true`, all `/api` endpoints (document intake, extraction, order review/editing, file download, and CSV export) require a valid `X-API-Key` header or `Authorization: Bearer <key>`. The `/health` endpoint remains open for container orchestration health checks.
- **Spreadsheet Formula Injection Prevention (CWE-1236):** Untrusted string values exported to CSV (e.g., vendor/customer names, SKUs, line descriptions) that begin with `=`, `+`, `-`, `@`, `\t`, or `\r` are prefixed with a single quote (`'`). This prevents formula execution in spreadsheet software (Microsoft Excel, LibreOffice Calc, Google Sheets) while preserving genuine numeric fields.
- **Error Leakage Prevention:** Internal database errors and system exceptions are logged securely on the server with stack traces and return generic HTTP 500 error messages to the client. No raw SQL strings, table names, or internal exceptions are exposed in API response bodies.
- **Human-in-the-Loop Safeguard:** Automated extractors and AI services are strictly prohibited from approving orders or marking them verified (`verified: false` by default). An order transitions to `approved` only through explicit human review and approval.
- **CORS Protection:** Configurable allowed origins via `CORS_ORIGINS` prevent unauthorized cross-origin requests.

---

## Known Limitations & Production Roadmap

The following items are intentional architectural boundaries of this MVP and should be addressed before multi-tenant public cloud deployment:

1. **Single-Tenant Architecture & Shared API Key:**
   - The current design is single-tenant, intended for an internal operations team at a single distributor.
   - All users or services sharing the configured `AUTH_API_KEY` have access to all uploaded documents and purchase orders. There is currently no per-user or per-organization data partitioning.
   - *Production Solution:* Introduce user identity management (OAuth2 / OIDC / JWT), organizational tenant identifiers (`tenant_id`) on all database tables, and database-level Row Level Security (RLS) to enforce strict multi-tenant data isolation.
   - *Deployment Warning:* Do not expose this MVP server directly to the public internet or across competing distributor clients without a secure reverse proxy and tenant isolation.

2. **Scanned PDF Documents (OCR):**
   - The current engine uses `pypdf` native text stream extraction.
   - PDFs scanned as pure raster images without an embedded text layer return HTTP 422: *"No selectable text was found in this PDF. Scanned PDFs require OCR."*
   - *Production Solution:* Integrate Tesseract OCR or cloud OCR (AWS Textract / Google Document AI) as a fallback stage for zero-text pages.

3. **Autonomous Business Actions:**
   - By design, the system does not execute automated payment charges, bank transfers, or autonomous order fulfillment without human verification.

