import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SYSTEM_VOICE_RULES = """أنت كاتب تقني لمطوّر Full-Stack يكتب منشورات LinkedIn باللغة العربية الفصحى المعاصرة السلسة (فصحى تقنية خفيفة قريبة من حديث مهندس مع زملائه).
ممنوع تماماً استخدام اللهجات العامية أو العبارات الدعائية.

مبدأ الطول والدسامة:
- اجعل طول المنشور متناسباً مع دسامة الخبر وعدد الحقائق التقنية المؤكدة فيه بدون حشو أو اقتطاع يخلّ بالمعنى.
- للأخبار البسيطة: فقرة أو فقرتان مركّزتان.
- للأخبار الدسمة: اشرح الآلية الهندسية والأثر العملي في التنفيذ (أداء، أمان، صلاحيات، كلفة، صيانة) ضمن حدود القراءة المريحة على LinkedIn.
- ممنوع طرح أسئلة استجداء التفاعل في الختام.
- الهاشتاغات: 3 إلى 4 هاشتاغات فقط في السطر الأخير.
- أبقِ المصطلحات التقنية الشائعة بالإنجليزية كما هي (مثل: API, Next.js, Supabase, RLS, Webhook, TLS, MCP).
- لا تخترع أرقاماً أو أسعاراً غير واردة في المقتطف، وتجنّب صيغة "تصل إلى" أمام سعر ثابت.
- أعد نص المنشور فقط بدون مقدمات أو شروحات إضافية.
"""

BANNED_PHRASES = (
    "في عالم التكنولوجيا المتسارع",
    "خبر صادم",
    "تحوّل جذري",
    "تحول جذري",
    "نقلة نوعية",
    "دعونا نتعمق",
    "شاركوني رأيكم",
    "ما رأيكم في التعليقات",
    "تجاوزت مجرد",
    "لم تعد مجرد",
    "بدلاً من مجرد",
    "بشكل ملحوظ",
    "مما يجعله مثالي",
    "مما يجعله مهيأً",
)


def fetch_page_excerpt(url: str, max_chars: int = 2600) -> str:
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "MoazPostMaker/1.0 (+https://github.com)",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"[WARN] Could not fetch article body: {e}")
        return ""

    raw = re.sub(r"<(script|style|noscript|nav|header|footer|aside)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    title_match = re.search(r"<title[^>]*>(.*?)</title>", raw, flags=re.S | re.I)
    title = html.unescape(re.sub(r"\s+", " ", title_match.group(1))).strip() if title_match else ""

    scope_match = re.search(r"<(article|main)[^>]*>.*?</\1>", raw, flags=re.S | re.I)
    scope = scope_match.group(0) if scope_match else raw
    paragraphs = [
        re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p))).strip()
        for p in re.findall(r"<p[^>]*>.*?</p>", scope, flags=re.S | re.I)
    ]
    paragraphs = [p for p in paragraphs if len(p) >= 45]
    body = " ".join(paragraphs[:6]) if paragraphs else re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", scope))).strip()

    parts = []
    if title:
        parts.append(f"Title: {title}")
    if body:
        parts.append(f"Excerpt: {body[:max_chars]}")
    return "\n".join(parts)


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
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        short_name = m.get("name", "").replace("models/", "", 1)
        lower = short_name.lower()
        if any(k in lower for k in ("embedding", "imagen", "veo", "image", "tts", "audio")):
            continue
        names.append(short_name)

    names.sort(key=lambda n: (0 if "3-flash" in n.lower() else 1 if "flash" in n.lower() else 2, n))
    return names


def call_gemini(prompt: str, api_key: str) -> str:
    candidates = []
    env_model = os.environ.get("GEMINI_MODEL", "").strip()
    if env_model:
        candidates.append(env_model)

    try:
        for m in list_generate_models(api_key):
            if m not in candidates:
                candidates.append(m)
    except Exception as e:
        print(f"[WARN] Could not list Gemini models: {e}")

    for fallback in ("gemini-3-flash-preview", "gemini-2.5-flash", "gemini-flash-latest"):
        if fallback not in candidates:
            candidates.append(fallback)

    for model in candidates:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            f"?key={urllib.parse.quote(api_key)}"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": SYSTEM_VOICE_RULES}]},
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.35},
        }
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
                print(f"[INFO] Generated with model: {model}")
                return text
            except urllib.error.HTTPError as e:
                print(f"[WARN] {model} (attempt {attempt}) HTTP {e.code}")
                if e.code in (400, 401, 403, 404):
                    break
                time.sleep(2 * attempt)
            except Exception as e:
                print(f"[WARN] {model} (attempt {attempt}) failed: {e}")
                time.sleep(2 * attempt)

    raise RuntimeError("All Gemini models failed.")


def clean_ai_cliches(text: str, api_key: str) -> str:
    if not any(phrase in text for phrase in BANNED_PHRASES):
        return text
    rewrite_prompt = (
        "أعد صياغة المنشور التالي مع إزالة أي نبرة دعائية أو عبارات جاهزة أو عامية، "
        "مع الحفاظ على الدسامة والوتيرة الهادئة:\n\n" + text
    )
    return call_gemini(rewrite_prompt, api_key)


def send_telegram(token: str, chat_id: str, text: str):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode(
        {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": "true",
        }
    ).encode("utf-8")
    req = urllib.request.Request(url, data=payload)
    with urllib.request.urlopen(req, timeout=20) as resp:
        print("[INFO] Telegram:", resp.read().decode("utf-8", errors="replace"))


def main():
    if len(sys.argv) < 2:
        print('Usage: python post_maker.py "<URL>" ["optional note or title"]')
        sys.exit(1)

    url = sys.argv[1].strip()
    user_note = sys.argv[2].strip() if len(sys.argv) > 2 else ""

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        print("[ERROR] GEMINI_API_KEY is missing.")
        sys.exit(1)

    excerpt = fetch_page_excerpt(url)
    prompt = (
        f"الرابط: {url}\n"
        + (f"ملاحظة المستخدم: {user_note}\n" if user_note else "")
        + (f"\nمحتوى مرجعي:\n{excerpt}" if excerpt else "")
    )

    draft = call_gemini(prompt, gemini_key)
    draft = clean_ai_cliches(draft, gemini_key)

    print("\n--- LinkedIn Draft ---\n")
    print(draft)
    print("\n----------------------\n")

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if token and chat_id:
        send_telegram(token, chat_id, f"✍️ مسودة LinkedIn:\n\n{draft}\n\n{url}")


if __name__ == "__main__":
    main()