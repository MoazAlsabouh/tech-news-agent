# دليل تشغيل خط أتمتة منشورات وبوسترات LinkedIn

دليل عملي شامل يبدأ من لحظة وصول الأخبار المجمّعة من الوكيل (Agent) إلى بوت تليجرام، مروراً بالتوليد والتعديل التفاعلي وتصيير البوسترات (أو السلاسل)، وصولاً إلى الاعتماد والنشر على LinkedIn.

## 1. المعمارية العامة

Agent (أخبار مجمّعة / روابط / Forward)
  └─▶ Telegram Bot (@moaz_ns_news_bot)
        └─▶ Cloudflare Worker (worker.js)
              ├─▶ التحقق من الهوية والـ Secret ومنع التكرار (update_id)
              ├─▶ استخراج الرابط + سحب مقتطف (fetchExcerpt)
              ├─▶ Gemini JSON (post + poster: tag, title, sub, chips, slide2)
              ├─▶ حفظ الجلسة (jobId) + إرسال المسودة + Inline Keyboard
              └─▶ repository_dispatch (render_poster) ─▶ GitHub Actions
                    └─▶ render_poster.py + poster.html (Playwright, 1080×1350)
                          ├─▶ poster_1.png (01 / OVERVIEW)
                          ├─▶ poster_2.png (02 / EXECUTION - اختياري)
                          └─▶ sendPhoto / sendMediaGroup إلى تليجرام
                                └─▶ مراجعة وتعديل بالأزرار ─▶ اعتماد ─▶ نشر على LinkedIn

## 2. المتغيرات والأسرار المطلوبة

### في Cloudflare Worker / Wrangler (wrangler.jsonc أو wrangler.toml)
- GITHUB_REPO: اسم المستودع بصيغة owner/repo (مثال: MoazAlsabouh/tech-news-agent)
- LINKEDIN_URL: رابط الحساب في التذييل (مثال: linkedin.com/in/moaz-alsabouh)

### الأسرار (Secrets)
- TELEGRAM_BOT_TOKEN: توكن البوت
- ALLOWED_CHAT_ID: معرّف المحادثة المصرّح لها
- GEMINI_API_KEY: مفتاح Gemini API
- GITHUB_TOKEN: توكن يملك صلاحية إرسال repository_dispatch إلى المستودع
- WEBHOOK_SECRET: اختياري للتحقق من ترويسة X-Telegram-Bot-Api-Secret-Token

### أسرار GitHub Actions
- TELEGRAM_BOT_TOKEN
- TELEGRAM_CHAT_ID

## 3. دورة العمل من لحظة وصول الأخبار المجمّعة من الإيجنت

### الخطوة 1: استقبال الأخبار المجمّعة في تليجرام
- يرسل الإيجنت (أو تقوم أنت بعمل Forward) رسالة تحتوي على رابط خبر أو عدة رسائل متتابعة، ويمكن إرفاق ملاحظة تقنية مختصرة (مثلاً: تركيز على RLS أو عدم ذكر أرقام غير مؤكدة).
- يستخرج الـ Worker أول رابط صالح عبر extractUrl، ويعتبر بقية النص note.
- إذا لم يوجد رابط، يرد البوت بطلب رابط صالح.
- ملاحظة للأخبار المجمّعة: إرسال كل خبر في رسالة مستقلة (أو دفعات قصيرة) يحافظ على دقة ربط jobId وurl بكل مسودة وبوستر.

### الخطوة 2: قراءة المصدر وتوليد الـ JSON المنظم
1. يحاول fetchExcerpt(url) سحب نص الصفحة (مهلة 8 ثوانٍ، بحد ~2200 حرف) وتنظيف وسوم HTML.
2. ترسل generateStructuredDraft الطلب إلى سلسلة نماذج Gemini (gemini-3-flash-preview ثم البدائل) مع SYSTEM_VOICE_RULES لإخراج JSON صارم:
   - post: نص منشور LinkedIn بالهيكل الثابت (ملاحظة أولى، خلاصة، زاوية تنفيذ، ختام حاسم بدون أسئلة، 3–4 هاشتاغات).
   - poster.tag: أحد التصنيفات الأربعة (BACKEND، SECURITY، AI INFRA، ARCHITECTURE).
   - poster.title: عنوان من 6 إلى 9 كلمات.
   - poster.sub: جملة إسناد واضحة.
   - poster.chips: حتى 3 شارات تقنية.
   - poster.slide2: شريحة ثانية اختيارية للتطبيق العملي.

### الخطوة 3: بناء الحمولة وحفظ الجلسة
- تُطبع القيم عبر normalizeTag وfitLine في buildPosterPayload.
- يُنشأ jobId ويُحفظ السجل (post، url، posterPayload) عبر saveJob.
- تُرسل المسودة إلى تليجرام مرفقة بلوحة أزرار Inline (buildKeyboard).

### الخطوة 4: تصيير البوستر أو السلسلة (Carousel)
1. يطلق triggerPosterWorkflow حدث repository_dispatch (render_poster) حاملاً client_payload.json.
2. في .github/workflows/render_poster.yml:
   - يستعيد كاش المتصفح/الخطوط ويضمن جاهزية Playwright.
   - يشغّل render_poster.py "$PAYLOAD_JSON" "out".
3. داخل render_poster.py:
   - يفتح poster.html وينتظر document.fonts.ready.
   - يضبط data-theme حسب التصنيف، ويعرض الشارات عبر bdi، ويضبط التذييل (Moaz Alsabouh + moazns.sy + LINKEDIN_URL).
   - يلتقط out/poster_1.png بقياس 1080×1350، ويلتقط out/poster_2.png إذا وُجدت slide2.
4. خطوة الإرسال:
   - شريحتان: sendMediaGroup كألبوم واحد.
   - شريحة واحدة: sendPhoto.

### الخطوة 5: المراجعة والتعديل عبر أزرار تليجرام
- تغيير التصنيف (SECURITY / AI INFRA / BACKEND / ARCH): يحدّث posterPayload.tag في الجلسة ويعيد تشغيل Workflow بنفس النص دون استدعاء Gemini.
- إعادة توليد الصورة: يعيد إرسال repository_dispatch بنفس الحمولة.
- اعتماد: يرسل رسالة تأكيد بالنسخة المعتمدة (post + url).

### الخطوة 6: النشر النهائي على LinkedIn
1. راجع الصورة أو السلسلة في تليجرام (العنوان، اتجاه BiDi، الشارات، التذييل).
2. انسخ نص الرسالة المعتمدة من رد الاعتماد.
3. ارفع الصور بالترتيب نفسه وانشر، وضع الرابط في النص أو في أول تعليق حسب أسلوبك.

## 4. قائمة فحص سريعة واستكشاف الأعطال

- "انتهت صلاحية الجلسة" عند الضغط على زر: طرد السجل من caches.default أو إعادة نشر Worker -> اربط saveJob / loadJob بـ Cloudflare KV.
- ظهور نص أو تصميم قديم في الصورة: نسيان push أو اختلاف الفرع في actions/checkout -> ارفع التعديلات وتحقق من commit التشغيل في Actions.
- عدم وصول الصورة بعد المسودة: فشل repository_dispatch أو نقص Secrets -> راجع سجل Actions وتأكد من GITHUB_TOKEN وTELEGRAM_*.
- فشل توليد المسودة: تعذر سحب الصفحة أو إخراج JSON غير صالح -> أعد الإرسال مع ملاحظة نصية مختصرة لتعويض المقتطف.