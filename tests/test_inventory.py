import unittest

from autopilotops.automation import extract_invoice_pdf, inventory_audit


class InventoryTests(unittest.TestCase):
    def test_inventory_discrepancies_and_duplicate_rejection(self):
        result = inventory_audit(
            [("DEMO-1", 4), ("DEMO-2", 7), ("DEMO-3", 0)],
            [("demo 1", 3), ("DEMO-4", 2), ("DEMO-3", 1)],
        )
        self.assertEqual([row["classification"] for row in result],
                         ["shortage", "missing_from_count", "overage", "missing_from_erp"])
        self.assertEqual(result[0]["difference"], -1)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            inventory_audit([("TEST-01", 1), ("test 01", 1)], [])
        with self.assertRaises(ValueError):
            inventory_audit([("TEST-02", True)], [])

    def test_rejects_non_pdf_before_parsing(self):
        with self.assertRaises(ValueError):
            extract_invoice_pdf(b"not a PDF")
