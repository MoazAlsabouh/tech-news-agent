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
    ("HN", "https://hnrss.org/frontpage", 1),
    ("Dev-Web", "https://dev.to/feed/tag/webdev", 2),
    ("Dev-JS", "https://dev.to/feed/tag/javascript", 2),
    ("Dev-React", "https://dev.to/feed/tag/react", 2),
    ("Dev-Python", "https://dev.to/feed/tag/python", 2),
    ("Dev-AI", "https://dev.to/feed/tag/ai", 2),
    ("Cloudflare", "https://blog.cloudflare.com/rss/", 1),
    ("Supabase", "https://supabase.com/rss.xml", 1),
    ("GitHub", "https://github.blog/feed/", 1),
    ("Web.dev", "https://web.dev/feed.xml", 1),
    ("Vercel", "https://vercel.com/atom", 1),
    ("Postgres", "https://planet.postgresql.org/rss20.xml", 1),
    ("SimonWillison", "https://simonwillison.net/atom/everything/", 1),
]

TECH_KEYWORDS = (
    "react",
    "next",
    "javascript",
    "typescript",
    "node",
    "python",
    "flask",
    "postgres",
    "postgresql",
    "sql",
    "database",
    "supabase",
    "firebase",
    "cloudflare",
    "vercel",
    "render",
    "docker",
    "kubernetes",
    "linux",
    "api",
    "webhook",
    "auth",
    "security",
    "vulnerability",
    "cve",
    "llm",
    "ai",
    "agent",
    "rag",
    "embeddings",
    "compiler",
    "browser",
    "web",
    "css",
    "html",
    "frontend",
    "backend",
    "fullstack",
)

BLOCK_KEYWORDS = (
    "endometriosis",
    "cancer",
    "oncology",
    "memecoin",
    "airdrop",
    "giveaway",
    "sponsored",
    "hiring",
    "job board",
    "horoscope",
    "wedding",
)

SPECIALIZED_SOURCES = {
    "Cloudflare",
    "Supabase",
    "Vercel",
    "GitHub",
    "Web.dev",
    "Postgres",
    "SimonWillison",
}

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


def is_relevant_item(source: str, title: str, summary: str) -> bool:
    haystack = f"{title} {summary}".lower()
    if any(bad in haystack for bad in BLOCK_KEYWORDS):
        return False
    if source.startswith("Dev-") or source in SPECIALIZED_SOURCES:
        return True
    return any(kw in haystack for kw in TECH_KEYWORDS)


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


def fetch_items(max_total: int = 12):
    per_source_queues = []
    seen_links = set()

    for source, url, quota in FEEDS:
        queue = []
        try:
            xml_data = fetch_xml_with_retry(url)
            root = ET.fromstring(xml_data)

            entries = root.findall(".//item")
            if not entries:
                entries = root.findall(f".//{ATOM_NS}entry")

            print(f"[INFO] {source}: found {len(entries)} entries")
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

                if not (title and link and link not in seen_links):
                    continue

                if not is_relevant_item(source, title, summary_raw):
                    continue

                seen_links.add(link)
                queue.append(
                    {
                        "source": source,
                        "title": title,
                        "summary": summary_raw,
                        "link": link,
                    }
                )
                if len(queue) >= quota:
                    break
        except Exception as e:
            print(f"[ERROR] {source} failed: {e}")

        if queue:
            per_source_queues.append(queue)

    # توزيع بنظام الجولات (Round-Robin) لضمان حضور كل المصادر
    items = []
    round_idx = 0
    while len(items) < max_total:
        added_in_round = False
        for queue in per_source_queues:
            if round_idx < len(queue):
                items.append(queue[round_idx])
                added_in_round = True
                if len(items) >= max_total:
                    break
        if not added_in_round:
            break
        round_idx += 1

    return items


def list_generate_models(api_key: str):
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models"
        f"?key={urllib.parse.quote(api_key)}"
    )
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    names = []
    for m in data.get("models", []):
        methods = m.get("supportedGenerationMethods", [])
        if "generateContent" not in methods:
            continue
        raw_name = m.get("name", "")
        short_name = raw_name.replace("models/", "", 1)
        lower = short_name.lower()
        if any(
            k in lower
            for k in (
                "embedding",
                "imagen",
                "veo",
                "decision",
                "aqa",
                "image",
                "tts",
                "audio",
            )
        ):
            continue
        names.append(short_name)

    def rank(name: str):
        low = name.lower()
        if "3-flash" in low or "3.0-flash" in low:
            return (0, name)
        if "flash" in low and "lite" not in low:
            return (1, name)
        if "flash" in low:
            return (2, name)
        return (3, name)

    names.sort(key=rank)
    return names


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

    candidates = []
    env_model = os.environ.get("GEMINI_MODEL", "").strip()
    if env_model:
        candidates.append(env_model)

    try:
        discovered = list_generate_models(api_key)
        print(f"[INFO] Available Gemini models: {discovered[:6]}")
        for m in discovered:
            if m not in candidates:
                candidates.append(m)
    except Exception as e:
        print(f"[WARN] Could not list Gemini models: {e}")

    for fallback in (
        "gemini-3-flash-preview",
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-flash-latest",
    ):
        if fallback not in candidates:
            candidates.append(fallback)

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }

    for model in candidates:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            f"?key={urllib.parse.quote(api_key)}"
        )
        for attempt in range(1, 3):
            try:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=40) as resp:
                    data = json.loads(resp.read().decode("utf-8"))

                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL)
                parsed = json.loads(text)
                print(f"[INFO] Summarized using Gemini model: {model}")
                return {
                    row["id"]: row
                    for row in parsed
                    if isinstance(row, dict) and "id" in row
                }
            except urllib.error.HTTPError as e:
                print(f"[WARN] Model {model} (attempt {attempt}) failed: HTTP {e.code}")
                if e.code in (400, 401, 403, 404):
                    break
                time.sleep(2 * attempt)
            except Exception as e:
                print(f"[WARN] Model {model} (attempt {attempt}) failed: {e}")
                time.sleep(2 * attempt)

    print("[WARN] Gemini summarization failed, falling back to raw titles.")
    return None


def send_telegram(token: str, chat_id: str, message: str):
    api_url = f"https://api.telegram.org/bot{token}/sendMessage"
    blocks = message.split("\n\n")
    chunks = []
    current = ""

    for block in blocks:
        candidate = f"{current}\n\n{block}".strip() if current else block
        if len(candidate) <= 3900:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = block

    if current:
        chunks.append(current)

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

    items = fetch_items(max_total=12)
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