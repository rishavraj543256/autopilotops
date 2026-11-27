import os
import unittest

import cv2
import numpy as np
from playwright.sync_api import sync_playwright

from autopilotops.automation import extract_invoice_pdf, inventory_audit, sample_pdf
from autopilotops.vision import locate_template, locate_verified_label


def grayscale(image: bytes):
    decoded = cv2.imdecode(np.frombuffer(image, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if decoded is None:
        raise ValueError("Could not decode screenshot")
    return decoded


class VisionIntegration(unittest.TestCase):
    def test_locates_template_and_rejects_ambiguous_result(self):
        rng = np.random.default_rng(9)
        sample = rng.integers(0, 256, (32, 48), dtype=np.uint8)
        screen = np.full((200, 300), 127, dtype=np.uint8)
        screen[49:81, 117:165] = sample
        match = locate_template(screen, sample)
        self.assertEqual((match.x, match.y, match.width, match.height), (117, 49, 48, 32))
        screen[100:132, 20:68] = sample
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            locate_template(screen, sample)

    def test_recovers_changed_selector_with_cv_and_ocr(self):
        style = (
            "<style>body{background:#eef3f5} .control{position:absolute;left:150px;top:96px;"
            "width:330px;height:62px;display:grid;place-items:center;"
            "font:bold 27px Arial,sans-serif;background:white;color:#111;margin:0;"
            "text-decoration:none;border:2px solid #333;box-sizing:border-box} </style>"
        )
        label = "Download Invoices"
        with sync_playwright() as driver:
            browser = driver.chromium.launch()
            try:
                context = browser.new_context(viewport={"width": 640, "height": 360}, device_scale_factor=1)
                context.route("**/*", lambda route: route.abort())
                page = context.new_page()
                page.set_content(style + f"<button class='control'>{label}</button>")
                template = grayscale(page.get_by_role("button", name=label).screenshot())
                page.set_content(style + f"<div class='control' onclick=\"document.title='verified'\">{label}</div>")
                self.assertEqual(page.get_by_role("button", name=label).count(), 0)
                screen = grayscale(page.screenshot())
                with self.assertRaisesRegex(ValueError, "approved control"):
                    locate_verified_label(screen, template, "Export Contacts")
                match = locate_verified_label(screen, template, label)
                page.mouse.click(match.x + match.width / 2, match.y + match.height / 2)
                self.assertEqual(page.title(), "verified")
                evidence = os.environ.get("AUTOPILOTOPS_RECOVERY_SCREENSHOT")
                if evidence:
                    page.screenshot(path=evidence)
            finally:
                browser.close()

    def test_extracts_actual_pdf_fields(self):
        self.assertEqual(extract_invoice_pdf(sample_pdf()), {
            "invoice_id": "INV-025", "vendor": "Alpine", "date": "2026-10-04", "amount": "125.50",
        })
        with self.assertRaises(ValueError):
            extract_invoice_pdf(b"not a PDF")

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
