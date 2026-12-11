"""ابزارهای سپر ایمنی متا برای محافظت از پیج‌های اینستاگرام در وین دایرکت."""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from django.urls import NoReverseMatch, reverse

from product.direct.constants import (
    AUTO_MESSAGE_DISCLOSURE_LABEL,
    META_DM_MAX_UTF8_BYTES,
    WINDIRECT_SAFETY_GUIDE_SLUG,
)

# تشخیص لینک و دامنه در متن (برای جلوگیری از قرار دادن لینک در پاسخ عمومی زیر کامنت)
_URL_REGEX = re.compile(
    r"(?:https?://\S+|www\.\S+|\b[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.(?:com|ir|net|org|io|me|co|ly|gg|shop|store|site|online|app|dev|ai|tv|cc|info|biz|pro|xyz|link|in|to)(?:/\S*)?\b)",
    re.IGNORECASE,
)

# تبدیل ارقام فارسی و عربی به لاتین برای تشخیص دقیق شماره کارت ۱۶ رقمی
_PERSIAN_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_CARD_NUMBER_REGEX = re.compile(r"(?<!\d)(?:\d{4}[\s\-‌]?){3}\d{4}(?!\d)")

# دامنه‌های رایج کوتاه‌کننده لینک (پرریسک از نظر فیلتر ضداسپم متا)
SHORTENER_DOMAINS: tuple[str, ...] = (
    "bit.ly",
    "tinyurl.com",
    "yun.ir",
    "b2n.ir",
    "zil.ink",
    "cutt.ly",
    "rb.gy",
    "is.gd",
    "shorturl.at",
    "t.ly",
    "ow.ly",
    "goo.gl",
    "plink.ir",
    "rizy.ir",
    "opizo.com",
    "t.co",
    "s.id",
    "gg.gg",
    "lnkd.in",
    "tiny.cc",
    "rebrand.ly",
    "bl.ink",
    "v.gd",
)

_SHORTENER_REGEX = re.compile(
    r"(?:https?://)?(?:www\.)?("
    + "|".join(re.escape(domain) for domain in SHORTENER_DOMAINS)
    + r")(?:/|\b)",
    re.IGNORECASE,
)

# خطاهای عادی/موقتی که نباید باعث نمایش هشدار محدودیت پیج شوند
_IGNORED_ERROR_MARKERS: tuple[str, ...] = (
    "outside of allowed window",
    "2534022",
    "no matching user",
    "user cannot receive",
    "timeout",
    "timed out",
    "connection reset",
    "502",
    "503",
    "504",
)

# خطاهای جدی متا که نیاز به بررسی فوری Page Support Inbox یا اتصال مجدد دارند
_SEVERE_META_ERROR_PATTERNS: tuple[tuple[tuple[str, ...], str, str, str], ...] = (
    (
        ("action block", "temporarily blocked", "spam", "368", "policy", "community standards", "restricted", "restrict", "disabled", "suspend"),
        "danger",
        "هشدار محدودیت یا تشخیص اسپم از سمت متا",
        "اینستاگرام ارسال یکی از پیام‌های این پیج را به دلیل محدودیت یا قوانین ضداسپم رد کرد. لطفاً ظرف ۷ روز آینده بخش «Support Inbox / Account Status» پیج خود را در اپلیکیشن اینستاگرام بررسی کنید و در صورت فعال بودن «فالو اجباری»، آن را به «دعوت به فالو» تغییر دهید.",
    ),
    (
        ("190", "invalid oauth", "access token", "session has expired", "token expired", "error validating access token"),
        "warning",
        "نیاز به تمدید اتصال رسمی پیج",
        "توکن دسترسی این پیج از سمت اینستاگرام منقضی یا لغو شده است. برای ادامه ارسال پاسخ هوشمند، از بخش «پیج‌های متصل» یک‌بار پیج را مجدداً متصل کنید.",
    ),
    (
        ("permission", "not authorized", "error code 10", "code\": 10", "code\": 200", "code\":10", "code\":200", "2018", "capabilities"),
        "warning",
        "خطای مجوز دسترسی اینستاگرام",
        "اینستاگرام مجوز ارسال پیام برای این پیج را محدود یا رد کرده است. لطفاً تنظیمات «Message Controls / Allow access to messages» و بخش «Account Status» پیج خود را بررسی کنید.",
    ),
)


def utf8_byte_length(text: str) -> int:
    """طول واقعی متن بر حسب بایت UTF-8 (معیار رسمی متا برای سقف ۱۰۰۰ بایت)."""
    return len((text or "").encode("utf-8"))


def contains_url(text: str) -> bool:
    """بررسی وجود لینک یا آدرس سایت در متن (برای مسدودسازی لینک در پاسخ عمومی کامنت)."""
    return bool(_URL_REGEX.search(text or ""))


def detect_card_number(text: str) -> bool:
    """تشخیص وجود شماره کارت ۱۶ رقمی (با ارقام فارسی، عربی یا لاتین) در متن دایرکت."""
    normalized = (text or "").translate(_PERSIAN_DIGIT_MAP)
    return bool(_CARD_NUMBER_REGEX.search(normalized))


def detect_shortened_urls(text: str) -> list[str]:
    """لیست دامنه‌های کوتاه‌کننده لینک شناسایی‌شده در متن یا نشانی دکمه را برمی‌گرداند."""
    found = [m.group(1).lower() for m in _SHORTENER_REGEX.finditer(text or "")]
    return list(dict.fromkeys(found))


def compose_safe_dm_text(
    text: str,
    *,
    follow_invite_text: str = "",
    append_auto_label: bool = False,
    max_bytes: int = META_DM_MAX_UTF8_BYTES,
) -> str:
    """
    متن نهایی دایرکت را با افزودن «دعوت نرم به فالو» و «(پیام خودکار 🤖)» می‌سازد
    و تضمین می‌کند خروجی هرگز از سقف ۱۰۰۰ بایت متا عبور نکند.
    """
    base = (text or "").strip()
    if not base:
        return ""

    result = base

    invite = (follow_invite_text or "").strip()
    if invite and invite not in result:
        candidate = f"{result}\n\n{invite}"
        if utf8_byte_length(candidate) <= max_bytes:
            result = candidate

    if append_auto_label and AUTO_MESSAGE_DISCLOSURE_LABEL not in result:
        candidate = f"{result}\n\n{AUTO_MESSAGE_DISCLOSURE_LABEL}"
        if utf8_byte_length(candidate) <= max_bytes:
            result = candidate
        else:
            compact_candidate = f"{result}\n{AUTO_MESSAGE_DISCLOSURE_LABEL}"
            if utf8_byte_length(compact_candidate) <= max_bytes:
                result = compact_candidate

    return result


def analyze_meta_error(error_obj: Any) -> Optional[dict[str, str]]:
    """
    خطای برگشتی در کال‌بک وبهوک BoxAPI را تحلیل می‌کند.
    فقط در صورت تشخیص خطای جدی متا (Action Block / Spam / Token / Permission) دیکشنری هشدار برمی‌گرداند.
    """
    if not error_obj:
        return None

    if isinstance(error_obj, (dict, list)):
        raw_str = json.dumps(error_obj, ensure_ascii=False)
    else:
        raw_str = str(error_obj)

    lowered = raw_str.strip().lower()
    if not lowered:
        return None

    for marker in _IGNORED_ERROR_MARKERS:
        if marker in lowered:
            return None

    for keywords, severity, title, message in _SEVERE_META_ERROR_PATTERNS:
        if any(kw in lowered for kw in keywords):
            return {
                "severity": severity,
                "title": title,
                "message": message,
                "raw_error": raw_str[:320],
            }

    return None


def get_safety_guide_url() -> str:
    """
    لینک مقاله راهنمای قوانین متا در بلاگ وین‌جاب را برمی‌گرداند.
    اگر مقاله هنوز منتشر نشده باشد، به‌صورت امن به لیست بلاگ برمی‌گردد تا هرگز 404 ندهد.
    """
    try:
        from blog.models import Post

        post = (
            Post.published.filter(slug=WINDIRECT_SAFETY_GUIDE_SLUG)
            .only("id", "slug")
            .first()
        )
        if post:
            return post.get_absolute_url()
    except Exception:
        pass

    try:
        return reverse("blog:list")
    except NoReverseMatch:
        return "/blog/list/"
