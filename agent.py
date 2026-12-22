import html
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

FEEDS = [
    ("HN", "https://hnrss.org/frontpage"),
    ("Dev.to", "https://dev.to/feed"),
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


def fetch_items(limit_per_feed: int = 3):
    items = []
    for source, url in FEEDS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)

            entries = root.findall(".//item")
            if not entries:
                entries = root.findall(f".//{ATOM_NS}entry")

            print(f"[INFO] {source}: found {len(entries)} entries")
            added = 0
            for entry in entries:
                title_el = first_element(entry, ["title", f"{ATOM_NS}title"])
                title = clean_html(title_el.text if title_el is not None else "")

                link = ""
                link_el = first_element(entry, ["link", f"{ATOM_NS}link"])
                if link_el is not None:
                    link = (link_el.text or link_el.attrib.get("href") or "").strip()

                if title and link:
                    items.append((source, title, link))
                    added += 1
                    if added >= limit_per_feed:
                        break
        except Exception as e:
            print(f"[ERROR] {source} failed: {e}")
    return items


def send_telegram(token: str, chat_id: str, message: str):
    api_url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode(
        {
            "chat_id": chat_id,
            "text": message,
            "disable_web_page_preview": "true",
        }
    ).encode("utf-8")
    req = urllib.request.Request(api_url, data=payload)
    with urllib.request.urlopen(req, timeout=15) as resp:
        body = resp.read().decode("utf-8", errors="replace")
        print(f"[INFO] Telegram response: {body}")


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    print(f"[INFO] Token set: {bool(token)}, Chat ID present: {bool(chat_id)}")

    items = fetch_items(limit_per_feed=3)
    print(f"[INFO] Total items collected: {len(items)}")
    if not items:
        print("[WARN] No items collected; skipping Telegram send.")
        return

    lines = ["📰 تحديثات تقنية مختارة:", ""]
    for idx, (source, title, link) in enumerate(items, start=1):
        lines.append(f"{idx}. [{source}] {title}")
        lines.append(link)
        lines.append("")

    send_telegram(token, chat_id, "\n".join(lines).strip())


if __name__ == "__main__":
    main()