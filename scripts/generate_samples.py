import io
from pathlib import Path
from pypdf import PdfWriter


def make_text_pdf(lines: list[str]) -> bytes:
    """Create a minimal valid PDF with extractable text."""
    # Build text stream
    stream_lines = ["BT", "/F1 12 Tf", "50 750 Td"]
    for i, line in enumerate(lines):
        # Escape parentheses and backslashes in PDF text string
        safe_line = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if i == 0:
            stream_lines.append(f"({safe_line}) Tj")
        else:
            stream_lines.append(f"0 -18 Td ({safe_line}) Tj")
    stream_lines.append("ET")
    stream_bytes = "\n".join(stream_lines).encode("latin1")

    # Header
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]

    # Obj 1: Catalog
    offsets.append(len(pdf))
    pdf.extend(b"1 0 obj <</Type /Catalog /Pages 2 0 R>> endobj\n")

    # Obj 2: Pages
    offsets.append(len(pdf))
    pdf.extend(b"2 0 obj <</Type /Pages /Kids [3 0 R] /Count 1>> endobj\n")

    # Obj 3: Page
    offsets.append(len(pdf))
    pdf.extend(
        b"3 0 obj <</Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources <</Font <</F1 4 0 R>>>> /Contents 5 0 R>> endobj\n"
    )

    # Obj 4: Font
    offsets.append(len(pdf))
    pdf.extend(b"4 0 obj <</Type /Font /Subtype /Type1 /BaseFont /Helvetica>> endobj\n")

    # Obj 5: Contents
    offsets.append(len(pdf))
    pdf.extend(f"5 0 obj <</Length {len(stream_bytes)}>> stream\n".encode("latin1"))
    pdf.extend(stream_bytes)
    pdf.extend(b"\nendstream\nendobj\n")

    # xref
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("latin1"))
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin1"))

    # trailer
    pdf.extend(
        f"trailer <</Size {len(offsets)} /Root 1 0 R>>\nstartxref\n{xref_offset}\n%%EOF\n".encode(
            "latin1"
        )
    )

    return bytes(pdf)


def make_blank_pdf() -> bytes:
    """Create a blank PDF with no text stream (simulates scanned un-OCRed PDF)."""
    buffer = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(buffer)
    return buffer.getvalue()


def generate_all_samples():
    output_dir = Path(__file__).resolve().parents[1] / "samples"
    output_dir.mkdir(exist_ok=True)

    # 1. Valid Standard Purchase Order
    valid_lines = [
        "PURCHASE ORDER",
        "Buyer: Harbor City Manufacturing",
        "Vendor: Summit Wholesale Distributors",
        "PO Number: HCM-PO-2026-1187",
        "Order Date: October 10, 2026",
        "Delivery Date: October 24, 2026",
        "Currency: USD",
        "Payment Terms: Net 30",
        "WH-4520 Industrial storage bins 20 $18.50 $370.00",
        "PK-1108 Protective packaging rolls 12 $24.00 $288.00",
        "GL-2040 Safety gloves, case of 100 5 $32.00 $160.00",
        "Subtotal: $818.00",
        "Tax: $65.44",
        "Shipping: $25.00",
        "Grand Total: $908.44",
    ]
    (output_dir / "sample_valid_po.pdf").write_bytes(make_text_pdf(valid_lines))

    # 2. Invalid Totals Purchase Order (triggers validation issues)
    invalid_totals_lines = [
        "PURCHASE ORDER",
        "Buyer: Metro Electrical Wholesalers",
        "Vendor: Industrial Copper Supply",
        "PO Number: METRO-PO-8820",
        "Order Date: October 11, 2026",
        "Delivery Date: November 01, 2026",
        "Currency: USD",
        "Payment Terms: Net 30",
        "CP-100 Heavy Copper Wire 10 $50.00 $500.00",
        "CP-200 Conduit Tubes 5 $40.00 $999.00",  # Incorrect line total! 5 * 40 != 999
        "Subtotal: $700.00",  # Incorrect subtotal!
        "Tax: $50.00",
        "Shipping: $30.00",
        "Grand Total: $1200.00",  # Incorrect grand total!
    ]
    (output_dir / "sample_invalid_totals.pdf").write_bytes(make_text_pdf(invalid_totals_lines))

    # 3. Missing Required Fields PO
    missing_fields_lines = [
        "PURCHASE ORDER",
        "Buyer: Northern Logistics Corp",
        # Missing Vendor!
        # Missing PO Number!
        "Order Date: October 12, 2026",
        "Currency: USD",
        "BX-01 Packing Boxes 100 $2.00 $200.00",
        "Subtotal: $200.00",
        "Tax: $16.00",
        "Shipping: $10.00",
        "Grand Total: $226.00",
    ]
    (output_dir / "sample_missing_fields.pdf").write_bytes(make_text_pdf(missing_fields_lines))

    # 4. Scanned / Unreadable PDF (requires OCR)
    (output_dir / "sample_scanned_unreadable.pdf").write_bytes(make_blank_pdf())

    print(f"Generated 4 sample PDF files in {output_dir}")


if __name__ == "__main__":
    generate_all_samples()
