
import hashlib
import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pypdf import PdfReader
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.models.document_upload import DocumentUpload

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

        # Force basic parsing of the document structure.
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
        raise HTTPException(status_code=400, detail="A filename is required.")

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
            raise HTTPException(status_code=400, detail="The file is empty.")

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