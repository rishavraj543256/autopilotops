from pathlib import Path

from playwright.sync_api import sync_playwright

SITE = "https://autopilotops-rishavraj.netlify.app/"

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 960}, accept_downloads=True)
    page.set_default_timeout(120000)
    page.goto(SITE, wait_until="domcontentloaded")
    page.get_by_role("button", name="Try Live Demo").click()
    page.get_by_role("button", name="Create checkpointed run").click()
    page.get_by_role("button", name="Run remaining stages").click()
    download_button = page.get_by_role("button", name="Download verified Excel report")
    with page.expect_download() as event:
        download_button.click()
    assert Path(event.value.path()).read_bytes().startswith(b"PK")
    page.evaluate("window.scrollTo(0, 0)")
    page.screenshot(path="production.jpg", quality=82, full_page=True)
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    print("Production browser checkpoint run, file download, and mobile overflow check passed")
    browser.close()
