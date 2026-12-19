
import hashlib
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pypdf import PdfReader
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.models.document_upload import DocumentUpload
from backend.app.services.ai_extractor import extract_purchase_order_hybrid
from backend.app.services.pdf_extractor import extract_text_from_pdf
from backend.app.services.po_field_extractor import extract_purchase_order
from backend.app.services.po_persistence import persist_purchase_order
from backend.app.services.po_validator import validate_purchase_order

router = APIRouter(prefix="/api/uploads", tags=["uploads"])

PROJECT_ROOT = Path(__file__).resolve().parents[4]
STORAGE_DIR = PROJECT_ROOT / "storage" / "uploads"
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MiB
CHUNK_SIZE = 64 * 1024
PDF_SIGNATURE = b"%PDF-"


def validate_pdf(path: Path) -> None:
    """Reject files that are not readable PDFs."""
    try:
        with path.open("rb") as stream:
            if stream.read(5) != PDF_SIGNATURE:
                raise ValueError("Missing PDF signature")

        reader = PdfReader(str(path), strict=True)

        if not reader.pages:
            raise ValueError("PDF contains no pages")

        _ = len(reader.pages)

    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a valid, readable PDF.",
        ) from exc


@router.post("", status_code=201)
def upload_pdf(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    original_filename = Path(file.filename or "").name.strip()

    if not original_filename:
        raise HTTPException(
            status_code=400,
            detail="A filename is required.",
        )

    if Path(original_filename).suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are accepted.",
        )

    STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    storage_id = uuid.uuid4()
    destination = STORAGE_DIR / f"{storage_id}.pdf"
    digest = hashlib.sha256()
    total_size = 0

    try:
        with destination.open("xb") as output:
            while chunk := file.file.read(CHUNK_SIZE):
                total_size += len(chunk)

                if total_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="File exceeds the 10 MiB upload limit.",
                    )

                digest.update(chunk)
                output.write(chunk)

        if total_size == 0:
            raise HTTPException(
                status_code=400,
                detail="The file is empty.",
            )

        validate_pdf(destination)

        record = DocumentUpload(
            original_filename=original_filename[:255],
            storage_key=f"{storage_id}.pdf",
            content_type="application/pdf",
            file_size=total_size,
            sha256_checksum=digest.hexdigest(),
            status="uploaded",
        )

        db.add(record)
        db.commit()
        db.refresh(record)

        return {
            "id": str(record.id),
            "filename": record.original_filename,
            "size_bytes": record.file_size,
            "status": record.status,
            "created_at": record.created_at,
        }

    except HTTPException:
        if destination.exists():
            destination.unlink()
        raise

    except Exception as exc:
        db.rollback()

        if destination.exists():
            destination.unlink()

        raise HTTPException(
            status_code=500,
            detail="The upload could not be saved.",
        ) from exc

    finally:
        file.file.close()


@router.get("")
def list_uploads(
    limit: int = 50,
    db: Session = Depends(get_db),
):
    """List uploaded documents with status and linked purchase orders."""
    uploads_list = (
        db.query(DocumentUpload)
        .order_by(DocumentUpload.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": str(u.id),
            "filename": u.original_filename,
            "size_bytes": u.file_size,
            "status": u.status,
            "created_at": u.created_at.isoformat() if u.created_at else None,
            "purchase_order_id": str(u.purchase_order.id) if u.purchase_order else None,
            "po_number": u.purchase_order.po_number if u.purchase_order else None,
        }
        for u in uploads_list
    ]


@router.get("/{upload_id}")
def get_upload(
    upload_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """Get details of a single uploaded document."""
    record = db.get(DocumentUpload, upload_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Uploaded document not found.")
    return {
        "id": str(record.id),
        "filename": record.original_filename,
        "size_bytes": record.file_size,
        "status": record.status,
        "created_at": record.created_at.isoformat() if record.created_at else None,
        "purchase_order_id": str(record.purchase_order.id) if record.purchase_order else None,
        "po_number": record.purchase_order.po_number if record.purchase_order else None,
    }


@router.get("/{upload_id}/file")
def get_uploaded_document_file(
    upload_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """Retrieve the original uploaded PDF securely."""
    record = db.get(DocumentUpload, upload_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Uploaded document not found.")

    stored_path = STORAGE_DIR / record.storage_key
    if not stored_path.is_file():
        raise HTTPException(status_code=404, detail="The stored PDF file could not be found.")

    return FileResponse(
        path=stored_path,
        media_type="application/pdf",
        filename=record.original_filename,
    )


@router.post("/{upload_id}/extract-text")
def extract_uploaded_pdf_text(
    upload_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """Extract text from a previously uploaded PDF."""
    record = db.get(DocumentUpload, upload_id)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Uploaded document not found.",
        )

    stored_path = STORAGE_DIR / record.storage_key

    if not stored_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="The stored PDF file could not be found.",
        )

    try:
        result = extract_text_from_pdf(stored_path)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="The stored PDF could not be read.",
        ) from exc

    extracted_text = result["text"]
    has_text = bool(extracted_text.strip())

    return {
        "upload_id": str(record.id),
        "filename": record.original_filename,
        "page_count": result["page_count"],
        "extraction_status": (
            "text_extracted" if has_text else "no_text_found"
        ),
        "verified": False,
        "text": extracted_text,
    }


@router.post("/{upload_id}/extract-po")
def extract_uploaded_purchase_order(
    upload_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """Extract structured purchase-order fields from an uploaded PDF and persist to PostgreSQL."""
    record = db.get(DocumentUpload, upload_id)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Uploaded document not found.",
        )

    if record.status == "processed" or (hasattr(record, "purchase_order") and record.purchase_order is not None):
        raise HTTPException(
            status_code=409,
            detail="Document has already been processed.",
        )

    stored_path = STORAGE_DIR / record.storage_key

    if not stored_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="The stored PDF file could not be found.",
        )

    try:
        pdf_result = extract_text_from_pdf(stored_path)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="The stored PDF could not be read.",
        ) from exc

    if not pdf_result["text"].strip():
        raise HTTPException(
            status_code=422,
            detail=(
                "No selectable text was found in this PDF. "
                "Scanned PDFs require OCR."
            ),
        )

    purchase_order, extraction_method = extract_purchase_order_hybrid(pdf_result["text"])
    validation_issues = validate_purchase_order(purchase_order)

    # Persist the extracted purchase order inside a database transaction
    po_record = persist_purchase_order(db, record, purchase_order)

    return {
        "purchase_order_id": str(po_record.id),
        "upload_id": str(record.id),
        "filename": record.original_filename,
        "page_count": pdf_result["page_count"],
        "extraction_method": extraction_method,
        "extraction_status": "fields_extracted",
        "validation_status": (
            "passed_checks" if not validation_issues else "need_review"
        ),
        "validation_issues": validation_issues,
        "verified": False,
        "purchase_order": {
            "id": str(po_record.id),
            "purchase_order_number": po_record.po_number,
            "buyer": po_record.customer.name,
            "vendor": po_record.vendor.name,
            "order_date": po_record.po_date.isoformat() if po_record.po_date else None,
            "delivery_date": (
                po_record.requested_delivery_date.isoformat()
                if po_record.requested_delivery_date
                else None
            ),
            "currency": po_record.currency,
            "payment_terms": po_record.payment_terms,
            "subtotal": float(po_record.subtotal),
            "tax": float(po_record.tax_amount),
            "shipping": float(po_record.shipping_amount),
            "discount": float(po_record.discount_amount),
            "grand_total": float(po_record.grand_total),
            "status": po_record.status,
            "verified": False,
            "line_items": [
                {
                    "id": str(line.id),
                    "line_number": line.line_number,
                    "sku": line.sku,
                    "description": line.description,
                    "quantity": float(line.quantity),
                    "unit": line.unit,
                    "unit_price": float(line.unit_price),
                    "line_total": float(line.line_total),
                }
                for line in po_record.order_lines
            ],
        },
    }