"""Bounded synthetic document and inventory operations."""
import re
from datetime import date
from decimal import Decimal


def sample_pdf() -> bytes:
    import pymupdf

    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((56, 72), "Invoice ID: INV-025\nVendor: Alpine\nDate: 2026-10-04\nAmount: 125.50")
        return document.tobytes()


def extract_invoice_pdf(data: bytes) -> dict:
    if not data.startswith(b"%PDF-") or len(data) > 1_000_000:
        raise ValueError("Expected a PDF of at most 1 MB")
    import pymupdf

    with pymupdf.open(stream=data, filetype="pdf") as document:
        if document.is_encrypted or not 1 <= len(document) <= 3:
            raise ValueError("Expected an unencrypted PDF with one to three pages")
        content = "\n".join(page.get_text() for page in document)
    values = {}
    for key, label, pattern in (
        ("invoice_id", "Invoice ID", r"[A-Z][A-Z0-9-]{0,39}"),
        ("vendor", "Vendor", r"[^\r\n]{1,100}"),
        ("date", "Date", r"[0-9]{4}-[0-9]{2}-[0-9]{2}"),
        ("amount", "Amount", r"(?:0|[1-9][0-9]{0,8})\.[0-9]{2}"),
    ):
        matches = re.findall(rf"^{label}:[ \t]*({pattern})[ \t]*$", content, re.MULTILINE)
        if len(matches) != 1:
            raise ValueError(f"Missing, invalid, or ambiguous PDF field: {key}")
        values[key] = matches[0].strip()
    if not values["vendor"]:
        raise ValueError("Missing vendor")
    date.fromisoformat(values["date"])
    values["amount"] = str(Decimal(values["amount"]))
    return values


def inventory_audit(erp: list[tuple[str, int]], counted: list[tuple[str, int]]) -> list[dict]:
    def index(rows):
        if len(rows) > 1_000:
            raise ValueError("Inventory exceeds the row limit")
        result = {}
        for sku, quantity in rows:
            code = re.sub(r"[\s-]+", "", sku.upper())
            if (not re.fullmatch(r"[A-Z0-9]{1,40}", code) or code in result
                    or type(quantity) is not int or not 0 <= quantity <= 1_000_000):
                raise ValueError("Invalid or duplicate inventory record")
            result[code] = quantity
        return result

    expected, observed = index(erp), index(counted)
    differences = []
    for sku in sorted(expected.keys() | observed.keys()):
        booked, physical = expected.get(sku), observed.get(sku)
        if booked == physical:
            continue
        classification = ("missing_from_count" if physical is None else "missing_from_erp" if booked is None
                          else "shortage" if physical < booked else "overage")
        differences.append({"sku": sku, "erp": booked, "counted": physical,
                            "difference": None if booked is None or physical is None else physical - booked,
                            "classification": classification})
    return differences
