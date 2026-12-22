import os
import sys
from pathlib import Path
from urllib.parse import quote
from playwright.sync_api import sync_playwright

title = sys.argv[1] if len(sys.argv) > 1 else "تحديث تقني جديد"
tag = sys.argv[2] if len(sys.argv) > 2 else "BACKEND"
source = sys.argv[3] if len(sys.argv) > 3 else "moazns.sy"
sub = sys.argv[4] if len(sys.argv) > 4 else ""
out_path = Path(sys.argv[5] if len(sys.argv) > 5 else "poster.png")

html_path = Path("poster.html").resolve().as_uri()

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 1400}, device_scale_factor=1)
    page.goto(html_path, wait_until="networkidle")

    page.fill("#tagInput", tag)
    page.fill("#sourceInput", source)
    page.fill("#headlineInput", title)
    if sub:
        page.fill("#subInput", sub)

    page.evaluate("""() => {
        const el = document.getElementById('poster');
        el.style.transform = 'scale(1)';
    }""")
    page.wait_for_timeout(400)

    poster = page.locator("#poster")
    poster.screenshot(path=str(out_path))
    browser.close()

print(f"Saved {out_path}")