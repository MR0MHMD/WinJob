"""تولید مقالات عمیق، ساختاریافته و کاربردی فارسی برای بلاگ وینجاب (اکوسیستم ۳۶۰ درجه)."""
import json
import re

import requests

ENDPOINT = "https://ai.chabokan.net/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-4.1-mini"


class GenerationError(Exception):
    """خطای امن و خوانا برای تولید مقاله."""


def _usage_from_payload(payload):
    raw_usage = payload.get("usage") if isinstance(payload, dict) else None
    usage = {}
    if isinstance(raw_usage, dict):
        for key in ("prompt_tokens", "completion_tokens", "total_tokens", "cost"):
            value = raw_usage.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                usage[key] = value
    return usage


def _extract_json_object(raw: str) -> str:
    s = (raw or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    start = s.find("{")
    end = s.rfind("}")
    if start != -1 and end != -1 and end > start:
        return s[start : end + 1]
    return s


def validate_article(raw, fallback_topic=None):
    try:
        article = json.loads(_extract_json_object(raw))
    except (ValueError, TypeError):
        raise GenerationError("پاسخ مدل JSON معتبر نیست؛ مقاله ذخیره نشد.") from None

    if not isinstance(article, dict):
        raise GenerationError("ساختار مقاله معتبر نیست.")

    topic = article.get("topic") or fallback_topic
    title = article.get("title")
    excerpt = article.get("excerpt") or ""
    meta_description = article.get("meta_description") or ""
    content = article.get("content")
    tags = article.get("tags")
    visual_concept = article.get("visual_concept")
    slug = article.get("slug")

    if not isinstance(topic, str) or not 5 <= len(topic.strip()) <= 500:
        raise GenerationError("موضوع تولیدشده معتبر نیست.")
    if not isinstance(title, str) or not 10 <= len(title.strip()) <= 220:
        raise GenerationError("عنوان مقاله خالی یا خارج از محدوده ۱۰ تا ۲۲۰ کاراکتر است.")
    word_count = len(str(content or "").split())
    if not isinstance(content, str) or not 500 <= word_count <= 2600:
        raise GenerationError(
            f"متن باید جامع و بین 500 تا ۲۶۰۰ کلمه باشد (خروجی فعلی: {word_count} کلمه)."
        )
    if not re.search(r"[؀-ۿ]", content):
        raise GenerationError("متن فارسی دریافت نشد.")
    if not isinstance(tags, list) or not 2 <= len(tags) <= 6:
        raise GenerationError("مقاله باید بین ۲ تا ۶ برچسب معتبر داشته باشد.")
    if any(not isinstance(tag, str) or not 2 <= len(tag.strip()) <= 60 for tag in tags):
        raise GenerationError("هر برچسب باید متنی و بین ۲ تا ۶۰ کاراکتر باشد.")
    if not isinstance(visual_concept, str) or not 20 <= len(visual_concept.strip()) <= 1000:
        raise GenerationError("ایده تصویری مقاله معتبر نیست.")
    if not isinstance(slug, str):
        raise GenerationError("اسلاگ مقاله معتبر نیست.")

    slug = slug.strip().lower()
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or len(slug) > 160:
        raise GenerationError("اسلاگ باید انگلیسی، حروف کوچک و فقط شامل حروف، عدد و خط تیره باشد.")

    return {
        "topic": topic.strip(),
        "title": title.strip(),
        "excerpt": str(excerpt).strip()[:400],
        "meta_description": str(meta_description).strip()[:165],
        "content": content.strip(),
        "tags": list(dict.fromkeys(tag.strip() for tag in tags)),
        "visual_concept": visual_concept.strip(),
        "slug": slug,
    }


def _request_article(user_payload, api_key, model):
    if not api_key or not api_key.strip():
        raise GenerationError("کلید CHABOKAN_API_KEY تنظیم نشده است.")
    if not model or not model.strip():
        raise GenerationError("شناسه مدل خالی است.")

    system = (
        "تو سردبیر ارشد و نویسنده تخصصی بلاگ «وینجاب» (سوپرپلتفرم ۳۶۰ درجه رشد کسب‌وکارها شامل "
        "وین‌دایرکت برای دایرکت هوشمند اینستاگرام، وین‌ادز برای تبلیغات هوشمند، وین‌فوروارد، "
        "وین‌مدیا برای تیم‌های تولید محتوا و وین‌مارکت) هستی. "
        "یک مقاله عمیق، تخصصی، عملی و خواندنی به زبان فارسی با لحن محترمانه و حرفه‌ای (خطاب «شما») بنویس "
        "که بین ۱۲۰۰ تا ۱۷۰۰ کلمه (حدود ۶ تا ۹ دقیقه زمان مطالعه) باشد و هیچ حرف کلیشه‌ای یا سطحی نداشته باشد. "
        "ساختار اجباری Markdown مقاله:\n"
        "1) مقدمه جذاب ۲ پاراگرافی که مسئله واقعی کسب‌وکارها را روشن کند (عنوان را داخل متن تکرار نکن).\n"
        "2) بین ۴ تا ۵ بخش اصلی با تیتر ## و زیربخش‌های ### دقیق و کاربردی.\n"
        "3) حداقل یک جدول مقایسه‌ای استاندارد Markdown (| ستون ۱ | ستون ۲ | ...).\n"
        "4) حداقل دو مثال عملی با مقایسه «❌ اشتباه رایج» و «✅ روش درست» داخل blockquote (>).\n"
        "5) یک بخش پایانی «چک‌لیست اجرایی» با فرمت چک‌لیست (- [ ] ...).\n"
        "قوانین کیفیت:\n"
        "- آمار، قیمت، درصد یا نقل‌قول ساختگی نساز و ادعای داده زنده نکن.\n"
        "- هر پاراگراف را در یک خط واحد بنویس (بدون خط‌شکنی اضافی وسط پاراگراف) و هیچ تگ HTML یا لینک خارجی اضافه نکن.\n"
        "- excerpt: خلاصه ۲ تا ۳ خطی جذاب فارسی (حداکثر ۳۲۰ کاراکتر).\n"
        "- meta_description: توضیح سئو فارسی بین ۱۲۰ تا ۱۵۸ کاراکتر.\n"
        "- visual_concept: توصیف کوتاه و دقیق انگلیسی برای کاور 3D دارک مدرن بدون هیچ متن یا لوگو.\n"
        "- slug: اسلاگ کوتاه و سئوپسند انگلیسی (lowercase با خط تیره، حداکثر ۸۰ کاراکتر).\n"
        "خروجی فقط یک JSON معتبر بدون code fence با این کلیدها باشد:\n"
        '{"topic":"...","title":"...","excerpt":"...","meta_description":"...",'
        '"content":"...","tags":["..."],"visual_concept":"...","slug":"..."}'
    )

    try:
        response = requests.post(
            ENDPOINT,
            headers={
                "Authorization": f"Bearer {api_key.strip()}",
                "Content-Type": "application/json",
            },
            json={
                "model": model.strip(),
                "temperature": 0.65,
                "max_tokens": 5500,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
                ],
            },
            timeout=(15, 150),
            allow_redirects=False,
        )
    except requests.Timeout:
        raise GenerationError("مهلت دریافت پاسخ از سرویس هوش مصنوعی تمام شد.") from None
    except requests.RequestException:
        raise GenerationError("ارتباط با سرویس هوش مصنوعی برقرار نشد.") from None

    if response.status_code != 200:
        raise GenerationError(f"سرویس هوش مصنوعی خطای HTTP {response.status_code} برگرداند.")

    try:
        payload = response.json()
        raw_text = payload["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise GenerationError("ساختار پاسخ سرویس هوش مصنوعی معتبر نیست.") from None

    return validate_article(raw_text, fallback_topic=user_payload.get("topic")), _usage_from_payload(payload)


def generate_article(topic, api_key, model=DEFAULT_MODEL):
    return _request_article({"mode": "manual_topic", "topic": topic}, api_key, model)


def generate_auto_article(category_name, recent_category_titles, recent_global_titles, api_key, model=DEFAULT_MODEL):
    return _request_article(
        {
            "mode": "auto_editorial",
            "category": category_name,
            "avoid_recent_category_titles": recent_category_titles[:20],
            "avoid_recent_global_titles": recent_global_titles[:30],
            "instruction": (
                "یک موضوع کاملاً تازه، کاربردی و غیرتکراری در دسته‌بندی بالا انتخاب کن "
                "که برای صاحبان کسب‌وکار، ادمین‌های اینستاگرام و بازاریابان ایرانی ارزش عملی بالا داشته باشد."
            ),
        },
        api_key,
        model,
    )
