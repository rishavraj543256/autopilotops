"""Playwright adapter for the fixed loopback ERP, with deny-by-default routing."""
from pathlib import Path

from playwright.sync_api import sync_playwright

from autopilotops.invoices import MAX_BYTES

ORIGIN = "http://127.0.0.1:8765"
ALLOWED = {ORIGIN + path for path in ("/", "/invoices", "/invoices.csv")}


def fetch_with_browser() -> bytes:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            context = browser.new_context(accept_downloads=True, service_workers="block")
            context.route("**/*", lambda route: route.continue_()
                          if route.request.url in ALLOWED and route.request.method == "GET" else route.abort())
            page = context.new_page()
            page.set_default_timeout(5000)
            page.goto(ORIGIN + "/", wait_until="domcontentloaded", timeout=5000)
            page.get_by_role("link", name="Pending invoices", exact=True).click()
            page.get_by_role("heading", name="Pending invoices", exact=True).wait_for()
            with page.expect_download(timeout=5000) as event:
                page.get_by_role("link", name="Download pending invoices", exact=True).click()
            download = event.value
            if download.suggested_filename != "pending-invoices.csv":
                raise ValueError("Unexpected sandbox download")
            with Path(download.path()).open("rb") as handle:
                content = handle.read(MAX_BYTES + 1)
            if len(content) > MAX_BYTES:
                raise ValueError("Sandbox download exceeds the byte limit")
            return content
        finally:
            browser.close()
