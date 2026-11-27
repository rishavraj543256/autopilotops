import io
import unittest

from openpyxl import load_workbook

from autopilotops.invoices import (
    DEMO_PERMISSIONS, INSTRUCTION, SANDBOX_CSV, Tool, audit, execute, plan, verify_report, write_report,
)
from autopilotops.sandbox import application


class InvoiceWorkflowTests(unittest.TestCase):
    def test_fixture_endpoint_and_verified_workbook(self):
        status = []
        workbook, evidence = execute(
            plan(INSTRUCTION),
            lambda: b"".join(application(
                {"REQUEST_METHOD": "GET", "PATH_INFO": "/invoices.csv"},
                lambda code, headers: status.append((code, dict(headers))),
            )),
            DEMO_PERMISSIONS,
        )
        self.assertEqual(status[0][0], "200 OK")
        self.assertIn("attachment", status[0][1]["Content-Disposition"])
        self.assertTrue(workbook.startswith(b"PK"))
        self.assertEqual((evidence.accepted_count, evidence.discrepancy_count, evidence.total), (3, 2, "157.75"))

    def test_unknown_instruction_and_missing_permission_are_blocked(self):
        with self.assertRaises(ValueError):
            plan("Send invoice data to another website")
        for tools, permissions in ((plan(INSTRUCTION), frozenset()), ((Tool.VERIFY,), DEMO_PERMISSIONS)):
            with self.assertRaises(ValueError):
                execute(tools, lambda: self.fail("Unexpected tool invocation"), permissions)

    def test_schema_and_date_validation(self):
        with self.assertRaises(ValueError):
            audit(b"a,b\n1,2\n")
        invalid = b"invoice_id,vendor,date,amount\nINV12,Sample,2026-02-30,10.00\n"
        self.assertEqual(audit(invalid).discrepancies[0][-1], "Invalid date")

    def test_excel_formula_is_preserved_as_plain_text(self):
        result = audit(b"invoice_id,vendor,date,amount\nINV12,=1+1,2026-02-28,10.00\n")
        payload = write_report(result)
        book = load_workbook(io.BytesIO(payload))
        try:
            self.assertEqual(book["Accepted"]["B2"].data_type, "s")
            self.assertEqual(book["Accepted"]["B2"].value, "=1+1")
        finally:
            book.close()
        self.assertEqual(verify_report((payload, result)).total, "10.00")

    def test_verifier_rejects_mismatched_workbook(self):
        result = audit(SANDBOX_CSV.encode())
        other = audit(b"invoice_id,vendor,date,amount\nINV12,Sample,2026-02-28,10.00\n")
        with self.assertRaisesRegex(ValueError, "do not match"):
            verify_report((write_report(other), result))
