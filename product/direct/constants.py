"""ثابت‌های مرکزی و تنظیمات استاندارد وین دایرکت (بدون نیاز به جدول اضافه در دیتابیس)."""

from __future__ import annotations

# ==================== تنظیمات BoxAPI ====================
BOXAPI_DEFAULT_BASE_URL: str = "https://api.sendbox.chat/api/v1"
BOXAPI_WALLET_DEFAULT_BASE_URL: str = "https://boxapi.ir/wallet/v1"
BOXAPI_DEFAULT_TIMEOUT: int = 15
BOXAPI_UPLOAD_TIMEOUT: int = 60
BOXAPI_POSTS_DEFAULT_LIMIT: int = 12
BOXAPI_POSTS_DEFAULT_FIELDS: tuple[str, ...] = (
    "id",
    "media_type",
    "media_url",
    "permalink",
    "caption",
    "timestamp",
)

# ==================== امنیت وبهوک و کش اشتراکی ====================
WEBHOOK_REPLAY_WINDOW_SECONDS: int = 300  # پنجره مجاز اختلاف زمان امضای HMAC (۵ دقیقه)
WEBHOOK_EVENT_DEDUP_TTL: int = 3600  # نگهداری شناسه رویداد برای جلوگیری از پردازش Retry تکراری (۱ ساعت)
POSTS_CACHE_TTL: int = 600  # نگهداری موقت لیست پست‌های دریافتی از وبهوک (۱۰ دقیقه)

# ==================== محدودیت‌های فایل مدیا در اینستاگرام / BoxAPI ====================
BOXAPI_MAX_IMAGE_MB: int = 8
BOXAPI_MAX_MEDIA_MB: int = 25
ORPHAN_MEDIA_GRACE_MINUTES: int = 30  # مهلت ایمنی فایل‌های «در انتظار» (۳۰ دقیقه) پیش از یتیم‌شدن و حذف

# ==================== محدودیت‌های استودیوی پاسخ هوشمند ====================
MAX_KEYWORDS: int = 3
MIN_COMMENT_REPLIES: int = 3
MAX_COMMENT_REPLIES: int = 5
MAX_RESPONSE_ITEMS: int = 5
MAX_BUTTONS_PER_MESSAGE: int = 3

# ==================== سپر ایمنی متا و محدودیت‌های رسمی دایرکت ====================
META_DM_MAX_UTF8_BYTES: int = 1000  # سقف رسمی متا: ۱۰۰۰ بایت UTF-8 (حدود ۴۵۰ تا ۴۸۰ حرف فارسی)
AUTO_MESSAGE_DISCLOSURE_LABEL: str = "(پیام خودکار 🤖)"
DEFAULT_FOLLOW_INVITE_TEXT: str = (
    "اگر این محتوا برات مفید بود، خوشحال می‌شیم پیجمون رو فالو کنی 🤍"
)
META_ERROR_ALERT_TTL: int = 7 * 24 * 3600  # نگهداری هشدار خطای متا در پنجره طلایی ۷ روزه Support Inbox
WINDIRECT_SAFETY_GUIDE_SLUG: str = "instagram-auto-dm-meta-rules-2026"

# ==================== پیشوندهای Postback و متن‌های پیش‌فرض ====================
CHECK_FOLLOW_PAYLOAD_PREFIX: str = "CHECK_FOLLOW_"
CONTENT_GATE_PAYLOAD_PREFIX: str = "SEND_CONTENT_"
INTERACTIVE_BUTTON_PREFIX: str = "BTN_TEXT:"

DEFAULT_FOLLOW_PROMPT_TEXT: str = "لطفاً پیج ما رو فالو کنید."
DEFAULT_FOLLOW_BUTTON_TEXT: str = "فالو کردم"
DEFAULT_FOLLOW_REMINDER_TEXT: str = (
    "هنوز پیج ما رو فالو نکردی رفیق! 🙃\n"
    "لطفاً اول فالو کن، بعد دکمه رو بزن."
)

DEFAULT_OPENING_PROMPT_TEXT: str = "برای دریافت محتوا روی دکمه زیر بزنید 👇"
DEFAULT_OPENING_BUTTON_TEXT: str = "دریافت محتوا"

# مدت دوره رایگان (ترایال) وین دایرکت به روز
TRIAL_DURATION_DAYS = 7

# پی‌لود دکمه انصراف از فرم مکالمه‌ای در دایرکت
FORM_CANCEL_PAYLOAD = "FORM_CANCEL"
