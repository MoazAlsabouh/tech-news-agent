import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

title = sys.argv[1] if len(sys.argv) > 1 else "تحديث تقني جديد"
tag = sys.argv[2] if len(sys.argv) > 2 else "BACKEND"
source = sys.argv[3] if len(sys.argv) > 3 else "moazns.sy"
sub = sys.argv[4] if len(sys.argv) > 4 else ""
out_path = Path(sys.argv[5] if len(sys.argv) > 5 else "poster.png")

html_path = Path("poster.html").resolve().as_uri()


def set_tag(page, tag_value: str) -> None:
    normalized = (tag_value or "BACKEND").strip().upper()
    has_option = page.locator(f'#tagInput option[value="{normalized}"]').count() > 0
    if has_option:
        page.select_option("#tagInput", normalized)
        page.evaluate(
            """(val) => {
                const select = document.getElementById('tagInput');
                if (select) {
                    select.dispatchEvent(new Event('input', { bubbles: true }));
                    select.dispatchEvent(new Event('change', { bubbles: true }));
                }
            }""",
            normalized,
        )
    else:
        page.evaluate(
            """(val) => {
                const select = document.getElementById('tagInput');
                if (select) {
                    const opt = document.createElement('option');
                    opt.value = val;
                    opt.textContent = val;
                    select.appendChild(opt);
                    select.value = val;
                    select.dispatchEvent(new Event('input', { bubbles: true }));
                    select.dispatchEvent(new Event('change', { bubbles: true }));
                }
                const view = document.getElementById('tagView');
                if (view) view.textContent = val;
            }""",
            normalized,
        )


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 1400}, device_scale_factor=1)
    page.goto(html_path, wait_until="networkidle")
    page.wait_for_selector("#poster", timeout=10000)

    set_tag(page, tag)
    page.fill("#sourceInput", source)
    page.fill("#headlineInput", title)
    if sub:
        page.fill("#subInput", sub)

    page.evaluate(
        """() => {
            const el = document.getElementById('poster');
            if (el) el.style.transform = 'scale(1)';
        }"""
    )
    page.wait_for_timeout(400)

    poster = page.locator("#poster")
    poster.screenshot(path=str(out_path))
    browser.close()

print(f"Saved {out_path}")