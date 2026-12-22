import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

FEEDS = [
    ("HN", "https://hnrss.org/frontpage"),
    ("Dev-Web", "https://dev.to/feed/tag/webdev"),
    ("Dev-JS", "https://dev.to/feed/tag/javascript"),
    ("Dev-React", "https://dev.to/feed/tag/react"),
    ("Dev-Python", "https://dev.to/feed/tag/python"),
    ("Dev-AI", "https://dev.to/feed/tag/ai"),
    ("Cloudflare", "https://blog.cloudflare.com/rss/"),
    ("Supabase", "https://supabase.com/rss.xml"),
]

ATOM_NS = "{http://www.w3.org/2005/Atom}"


def clean_html(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def first_element(parent, names):
    for name in names:
        el = parent.find(name)
        if el is not None:
            return el
    return None


def fetch_xml_with_retry(url: str, retries: int = 3, timeout: int = 25) -> bytes:
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "MoazTechNewsAgent/1.0 (+https://github.com)",
                    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(2 * attempt)
    raise last_err


def fetch_items(limit_per_feed: int = 2, max_total: int = 12):
    items = []
    seen_links = set()

    for source, url in FEEDS:
        if len(items) >= max_total:
            break
        try:
            xml_data = fetch_xml_with_retry(url)
            root = ET.fromstring(xml_data)

            entries = root.findall(".//item")
            if not entries:
                entries = root.findall(f".//{ATOM_NS}entry")

            print(f"[INFO] {source}: found {len(entries)} entries")
            added = 0
            for entry in entries:
                title_el = first_element(entry, ["title", f"{ATOM_NS}title"])
                title = clean_html(title_el.text if title_el is not None else "")

                desc_el = first_element(
                    entry,
                    ["description", "summary", f"{ATOM_NS}summary", "content"],
                )
                summary_raw = clean_html(
                    desc_el.text if desc_el is not None else ""
                )[:260]

                link = ""
                link_el = first_element(entry, ["link", f"{ATOM_NS}link"])
                if link_el is not None:
                    link = (link_el.text or link_el.attrib.get("href") or "").strip()

                if title and link and link not in seen_links:
                    seen_links.add(link)
                    items.append(
                        {
                            "source": source,
                            "title": title,
                            "summary": summary_raw,
                            "link": link,
                        }
                    )
                    added += 1
                    if added >= limit_per_feed or len(items) >= max_total:
                        break
        except Exception as e:
            print(f"[ERROR] {source} failed: {e}")

    return items


def summarize_with_gemini(items, api_key: str):
    if not api_key:
        return None

    compact_items = [
        {
            "id": i + 1,
            "source": it["source"],
            "title": it["title"],
            "excerpt": it["summary"],
        }
        for i, it in enumerate(items)
    ]

    prompt = (
        "أنت مساعد تقني لمبرمج ويب Full-Stack (JS/React/Python, PostgreSQL, Firebase, "
        "Supabase, Vercel, Render, Cloudflare, AI). "
        "للمقالات التالية، أعد JSON فقط على شكل مصفوفة بالترتيب نفسه، كل عنصر يحتوي على:\n"
        '- "id": نفس الرقم\n'
        '- "title_ar": عنوان عربي دقيق ومختصر\n'
        '- "summary_ar": تلخيص عربي واضح في سطر واحد (أهمية الخبر للمطور)\n'
        "بدون أي نص إضافي أو Markdown fences.\n\n"
        + json.dumps(compact_items, ensure_ascii=False)
    )

    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        f"?key={urllib.parse.quote(api_key)}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }

    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        text = (
            data["candidates"][0]["content"]["parts"][0]["text"].strip()
        )
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL)
        parsed = json.loads(text)
        return {row["id"]: row for row in parsed if isinstance(row, dict) and "id" in row}
    except Exception as e:
        print(f"[WARN] Gemini summarization failed, falling back to raw titles: {e}")
        return None


def send_telegram(token: str, chat_id: str, message: str):
    api_url = f"https://api.telegram.org/bot{token}/sendMessage"
    # تقسيم الرسالة إذا تجاوزت حد تليجرام (4096 حرف)
    chunks = [message[i : i + 3900] for i in range(0, len(message), 3900)]
    for chunk in chunks:
        payload = urllib.parse.urlencode(
            {
                "chat_id": chat_id,
                "text": chunk,
                "disable_web_page_preview": "true",
            }
        ).encode("utf-8")
        req = urllib.request.Request(api_url, data=payload)
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            print(f"[INFO] Telegram response: {body}")


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()

    items = fetch_items(limit_per_feed=2, max_total=10)
    print(f"[INFO] Total items collected: {len(items)}")
    if not items:
        print("[WARN] No items collected; skipping Telegram send.")
        return

    ai_map = summarize_with_gemini(items, gemini_key) if gemini_key else None

    lines = ["📰 موجز الويب والتقنية اليومي:", ""]
    for idx, it in enumerate(items, start=1):
        ai_row = ai_map.get(idx) if ai_map else None
        title = (ai_row or {}).get("title_ar") or it["title"]
        summary = (ai_row or {}).get("summary_ar") or it["summary"]

        lines.append(f"{idx}. [{it['source']}] {title}")
        if summary:
            lines.append(f"   • {summary}")
        lines.append(f"   {it['link']}")
        lines.append("")

    send_telegram(token, chat_id, "\n".join(lines).strip())


if __name__ == "__main__":
    main()