"""Scenario A: validate synthetic invoices and independently verify the report."""

import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Callable

from openpyxl import Workbook, load_workbook

MAX_BYTES = 256_000
MAX_ROWS = 1_000
INSTRUCTION = "download pending invoices, identify duplicates, validate amounts, and generate a discrepancy report"
FIELDS = ("invoice_id", "vendor", "date", "amount")
SANDBOX_CSV = """invoice_id,vendor,date,amount
INV-001,Northwind,2026-10-01,100.25
inv 001,Northwind,2026-10-01,100.25
INV-002,Alpine,2026-10-02,45.50
INV-003,Alpine,2026-10-03,-1.00
INV-004,Contoso,2026-10-04,12.00
"""


class Tool(str, Enum):
    FETCH = "download_pending_invoices"
    VALIDATE = "validate_invoice_records"
    EXPORT = "write_discrepancy_workbook"
    VERIFY = "verify_discrepancy_workbook"


PLAN = tuple(Tool)


@dataclass(frozen=True)
class ToolSpec:
    input_type: type
    output_type: type
    permission: str
    timeout_seconds: int
    idempotent: bool = True


@dataclass(frozen=True)
class Audit:
    accepted: tuple
    discrepancies: tuple
    total: Decimal


@dataclass(frozen=True)
class Verification:
    accepted_count: int
    discrepancy_count: int
    total: str
    sha256: str


REGISTRY = {
    Tool.FETCH: ToolSpec(type(None), bytes, "read_synthetic_sandbox", 5),
    Tool.VALIDATE: ToolSpec(bytes, Audit, "process_synthetic_data", 5),
    Tool.EXPORT: ToolSpec(Audit, bytes, "generate_synthetic_report", 5),
    Tool.VERIFY: ToolSpec(tuple, Verification, "verify_synthetic_report", 5),
}
DEMO_PERMISSIONS = frozenset(spec.permission for spec in REGISTRY.values())


def plan(instruction: str) -> tuple[Tool, ...]:
    if len(instruction) > 300:
        raise ValueError("Instruction exceeds the demo limit")
    normalized = " ".join(instruction.casefold().strip().rstrip(".").split())
    if normalized != INSTRUCTION:
        raise ValueError("Choose the supported pending-invoice discrepancy workflow")
    return PLAN


def audit(raw: bytes) -> Audit:
    if len(raw) > MAX_BYTES:
        raise ValueError("Invoice input exceeds the byte limit")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    if reader.fieldnames != list(FIELDS):
        raise ValueError("Unexpected invoice schema")
    accepted, discrepancies, seen = [], [], set()
    total = Decimal("0.00")
    for line, row in enumerate(reader, 2):
        if line > MAX_ROWS + 1:
            raise ValueError("Invoice row limit exceeded")
        if None in row or any(value is None for value in row.values()):
            discrepancies.append((line, "", "Bad CSV field count"))
            continue
        identifier = re.sub(r"[\s-]+", "", row["invoice_id"].upper())
        reason = None
        amount = Decimal("0.00")
        if not re.fullmatch(r"[A-Z0-9]{1,40}", identifier) or not row["vendor"].strip():
            reason = "Invalid identifier or missing vendor"
        elif not re.fullmatch(r"(?:0|[1-9][0-9]{0,8})\.[0-9]{2}", row["amount"]):
            reason = "Invalid amount"
        else:
            amount = Decimal(row["amount"])
            try:
                if date.fromisoformat(row["date"]).isoformat() != row["date"]:
                    raise ValueError()
            except ValueError:
                reason = "Invalid date"
        if reason is None and identifier in seen:
            reason = "Duplicate invoice"
        if reason:
            discrepancies.append((line, identifier[:40], reason))
        else:
            seen.add(identifier)
            accepted.append((identifier, row["vendor"].strip(), row["date"], str(amount)))
            total += amount
    return Audit(tuple(accepted), tuple(discrepancies), total)


def write_report(result: Audit) -> bytes:
    book = Workbook()
    accepted = book.active
    accepted.title = "Accepted"
    accepted.append(FIELDS)
    for record in result.accepted:
        accepted.append(record)
        for cell in accepted[accepted.max_row]:
            cell.data_type = "s"
    problems = book.create_sheet("Discrepancies")
    problems.append(("line", "invoice_id", "reason"))
    for line, identifier, reason in result.discrepancies:
        problems.append((line, identifier or None, reason))
        problems.cell(problems.max_row, 2).data_type = "s"
    summary = book.create_sheet("Summary")
    summary.append(("accepted", "discrepancies", "total"))
    summary.append((len(result.accepted), len(result.discrepancies), str(result.total)))
    content = io.BytesIO()
    book.save(content)
    return content.getvalue()


def verify_report(payload: tuple) -> Verification:
    workbook, expected = payload
    if len(workbook) > MAX_BYTES:
        raise ValueError("Report exceeds the artifact limit")
    book = load_workbook(io.BytesIO(workbook), read_only=True, data_only=False)
    try:
        accepted = tuple(book["Accepted"].values)
        discrepancies = tuple(book["Discrepancies"].values)
        summary = tuple(book["Summary"].values)
        expected_total = str(expected.total)
        if accepted != (FIELDS, *expected.accepted):
            raise ValueError("Accepted records do not match the validation result")
        normalized = tuple((line, identifier or None, reason) for line, identifier, reason in expected.discrepancies)
        if discrepancies != (("line", "invoice_id", "reason"), *normalized):
            raise ValueError("Discrepancies do not match the validation result")
        if summary != (("accepted", "discrepancies", "total"),
                       (len(expected.accepted), len(expected.discrepancies), expected_total)):
            raise ValueError("Report totals do not match the validation result")
    finally:
        book.close()
    return Verification(len(expected.accepted), len(expected.discrepancies), expected_total,
                        hashlib.sha256(workbook).hexdigest())


def execute(tools: tuple[Tool, ...], fetch: Callable[[], bytes], permissions: frozenset[str]):
    if tools != PLAN or any(REGISTRY[tool].permission not in permissions for tool in tools):
        raise ValueError("Plan order or tool permissions rejected")
    source = fetch()
    result = audit(source)
    workbook = write_report(result)
    return workbook, verify_report((workbook, result))
