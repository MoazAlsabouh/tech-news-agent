import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

SEEN_FILE = "seen_urls.json"
MAX_SEEN_URLS = 1200
MIN_SCORE_THRESHOLD = 7  # نرسل فقط العناصر التي درجتها > 7

VALID_TAGS = ("BACKEND", "SECURITY", "AI INFRA", "ARCHITECTURE")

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
    # مصادر إضافية للأمن، البنية التحتية، قواعد البيانات، والذكاء الاصطناعي
    ("PortSwigger", "https://portswigger.net/daily-swig/feed", 1),
    ("TrailOfBits", "https://blog.trailofbits.com/feed/", 1),
    ("OWASP", "https://owasp.org/feed.xml", 1),
    ("SQLite", "https://sqlite.org/forum/forummain.rss", 1),
    ("DuckDB", "https://duckdb.org/feed.xml", 1),
    ("HuggingFace", "https://huggingface.co/blog/feed.xml", 1),
    ("Kubernetes", "https://kubernetes.io/feed.xml", 1),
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
    "job",
    "merch",
    "webinar",
    "podcast",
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
    "PortSwigger",
    "TrailOfBits",
    "OWASP",
    "SQLite",
    "DuckDB",
    "HuggingFace",
    "Kubernetes",
}

ATOM_NS = "{http://www.w3.org/2005/Atom}"


def load_seen_urls():
    if not os.path.exists(SEEN_FILE):
        return []
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception as e:
        print(f"[WARN] Could not load {SEEN_FILE}: {e}")
        return []


def save_seen_urls(urls_list):
    trimmed = urls_list[-MAX_SEEN_URLS:]
    try:
        with open(SEEN_FILE, "w", encoding="utf-8") as f:
            json.dump(trimmed, f, ensure_ascii=False, indent=2)
        print(f"[INFO] Saved {len(trimmed)} seen URLs to {SEEN_FILE}")
    except Exception as e:
        print(f"[WARN] Could not save {SEEN_FILE}: {e}")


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


def normalize_tag(raw_tag: str, source: str = "", title: str = "") -> str:
    cleaned = re.sub(r"\s+", " ", (raw_tag or "").strip().upper())
    if cleaned == "ARCH":
        return "ARCHITECTURE"
    if cleaned in VALID_TAGS:
        return cleaned

    hay = f"{source} {title}".lower()
    if any(k in hay for k in ("security", "cve", "auth", "waf", "zero trust", "vulnerability", "portswigger", "trailofbits", "owasp")):
        return "SECURITY"
    if any(k in hay for k in ("llm", "ai", "agent", "rag", "embeddings", "simonwillison", "huggingface")):
        return "AI INFRA"
    if any(k in hay for k in ("architecture", "compiler", "distributed", "system design", "kubernetes")):
        return "ARCHITECTURE"
    return "BACKEND"


def fetch_xml_with_retry(url: str, retries: int = 2, timeout: int = 20) -> bytes:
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


def fetch_items(seen_links_set, max_total: int = 18):
    per_source_queues = []
    local_seen = set(seen_links_set)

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

                if not (title and link and link not in local_seen):
                    continue

                if not is_relevant_item(source, title, summary_raw):
                    continue

                local_seen.add(link)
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

    # توزيع بنظام الجولات (Round-Robin) لضمان حضور المصادر المختلفة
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
        '- "score": رقم من 1 إلى 10 يعبّر عن الأهمية العملية لـ Full-Stack / Security / AI Infra\n'
        '- "tag": واحد فقط من ("BACKEND", "SECURITY", "AI INFRA", "ARCHITECTURE")\n'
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

    seen_list = load_seen_urls()
    seen_set = set(seen_list)
    print(f"[INFO] Loaded {len(seen_list)} previously seen URLs")

    items = fetch_items(seen_set, max_total=18)
    print(f"[INFO] Total new items collected: {len(items)}")
    if not items:
        print("[INFO] No new items today; skipping Telegram send.")
        return

    ai_map = summarize_with_gemini(items, gemini_key) if gemini_key else None

    enriched = []
    for idx, it in enumerate(items, start=1):
        ai_row = ai_map.get(idx) if ai_map else None
        raw_score = (ai_row or {}).get("score", 8)
        try:
            score = float(raw_score)
        except (TypeError, ValueError):
            score = 8.0

        tag = normalize_tag(
            (ai_row or {}).get("tag", ""),
            source=it["source"],
            title=it["title"],
        )
        title = (ai_row or {}).get("title_ar") or it["title"]
        summary = (ai_row or {}).get("summary_ar") or it["summary"]

        enriched.append(
            {
                **it,
                "title": title,
                "summary": summary,
                "score": score,
                "tag": tag,
            }
        )

    qualified = [row for row in enriched if row["score"] > MIN_SCORE_THRESHOLD]
    if not qualified:
        qualified = sorted(enriched, key=lambda r: r["score"], reverse=True)[:3]
        print("[INFO] No items above threshold; keeping top 3 fallback items.")

    lines = ["📰 موجز الويب والتقنية اليومي:", ""]
    for idx, row in enumerate(qualified, start=1):
        lines.append(f"{idx}. [{row['source']}] [TAG: {row['tag']}] ({row['score']:.0f}/10) {row['title']}")
        if row["summary"]:
            lines.append(f"   • {row['summary']}")
        lines.append(f"   {row['link']}")
        lines.append("")

    send_telegram(token, chat_id, "\n".join(lines).strip())

    new_links = [it["link"] for it in items]
    seen_list.extend(new_links)
    save_seen_urls(seen_list)


if __name__ == "__main__":
    main()