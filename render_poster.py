import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

payload_arg = sys.argv[1] if len(sys.argv) > 1 else "{}"
out_dir = Path(sys.argv[2] if len(sys.argv) > 2 else ".")
out_dir.mkdir(parents=True, exist_ok=True)

data = json.loads(payload_arg) if payload_arg.strip().startswith("{") else {
    "title": sys.argv[1] if len(sys.argv) > 1 else "تحديث تقني جديد",
    "tag": sys.argv[2] if len(sys.argv) > 2 else "BACKEND",
    "source": sys.argv[3] if len(sys.argv) > 3 else "moazns.sy",
    "sub": sys.argv[4] if len(sys.argv) > 4 else "",
    "chips": ["MCP", "API"],
    "linkedin": "linkedin.com/in/moaz-alsabouh",
    "slides": [],
}

html_path = Path(__file__).resolve().parent / "poster.html"
html_uri = html_path.resolve().as_uri()

slides = [{"slide": "1", "title": data.get("title", ""), "sub": data.get("sub", "")}]
for s in (data.get("slides") or [])[:1]:
    s_title = (s.get("title") or "").strip()
    s_sub = (s.get("sub") or "").strip()
    if s_title or s_sub:
        slides.append({
            "slide": "2",
            "title": s_title or data.get("title", ""),
            "sub": s_sub,
        })

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 1420}, device_scale_factor=1)
    page.goto(html_uri, wait_until="domcontentloaded")
    page.wait_for_selector("#poster", timeout=15000)
    page.evaluate("async () => { await document.fonts.ready; }")

    tag = (data.get("tag") or "BACKEND").strip().upper()
    source = data.get("source") or "moazns.sy"
    chips = ", ".join(data.get("chips") or [])
    linkedin = data.get("linkedin") or "linkedin.com/in/moaz-alsabouh"

    for item in slides:
        page.evaluate(
            """({ tag, slide, source, title, sub, chips, linkedin }) => {
                const setVal = (id, v) => {
                    const el = document.getElementById(id);
                    if (!el) return;
                    if (el.tagName === 'SELECT' && ![...el.options].some(o => o.value === v)) {
                        const opt = document.createElement('option');
                        opt.value = v;
                        opt.textContent = v;
                        el.appendChild(opt);
                    }
                    el.value = v;
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                };
                setVal('tagInput', tag);
                setVal('slideInput', slide);
                setVal('sourceInput', source);
                setVal('headlineInput', title);
                setVal('subInput', sub);
                setVal('chipsInput', chips);
                setVal('linkedinInput', linkedin);
                const poster = document.getElementById('poster');
                if (poster) {
                    poster.style.transform = 'scale(1)';
                    poster.style.transformOrigin = 'top left';
                }
            }""",
            {
                "tag": tag,
                "slide": item["slide"],
                "source": source,
                "title": item["title"],
                "sub": item["sub"],
                "chips": chips,
                "linkedin": linkedin,
            },
        )
        page.wait_for_timeout(350)
        out_file = out_dir / f"poster_{item['slide']}.png"
        page.locator("#poster").screenshot(path=str(out_file))
        print(f"Saved {out_file}")

    browser.close()