import os
import re
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET

FEEDS = [
    ("HN", "https://hnrss.org/frontpage"),
    ("Dev.to", "https://dev.to/feed"),
]


def clean_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text or "")
    return re.sub(r"\s+", " ", text).strip()


def fetch_items(limit_per_feed: int = 3):
    items = []
    for source, url in FEEDS:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        entries = root.findall(".//item") or root.findall(
            ".//{http://www.w3.org/2005/Atom}entry"
        )
        for entry in entries[:limit_per_feed]:
            title_el = entry.find("title") or entry.find(
                "{http://www.w3.org/2005/Atom}title"
            )
            title = clean_html(title_el.text if title_el is not None else "")

            link = ""
            link_el = entry.find("link")
            if link_el is not None:
                link = (link_el.text or link_el.attrib.get("href") or "").strip()
            if not link:
                atom_link = entry.find("{http://www.w3.org/2005/Atom}link")
                if atom_link is not None:
                    link = (atom_link.attrib.get("href") or "").strip()

            if title and link:
                items.append((source, title, link))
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
        resp.read()


def main():
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]

    items = fetch_items(limit_per_feed=3)
    if not items:
        return

    lines = ["📰 تحديثات تقنية مختارة:", ""]
    for idx, (source, title, link) in enumerate(items, start=1):
        lines.append(f"{idx}. [{source}] {title}")
        lines.append(link)
        lines.append("")

    send_telegram(token, chat_id, "\n".join(lines).strip())


if __name__ == "__main__":
    main()