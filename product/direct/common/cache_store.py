"""ذخیره‌سازی سبک و اشتراکی بین ورکرهای Gunicorn برای پست‌ها، همگام‌سازی پیج‌ها، Idempotency و هشدارهای متا."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any, Optional

from django.conf import settings
from django.core.cache.backends.filebased import FileBasedCache

from product.direct.constants import (
    META_ERROR_ALERT_TTL,
    POSTS_CACHE_TTL,
    WEBHOOK_EVENT_DEDUP_TTL,
)

_CACHE_INSTANCE: Optional[FileBasedCache] = None
BOXAPI_ACCOUNTS_CACHE_KEY = "direct:boxapi_accounts_map"
BOXAPI_ACCOUNTS_CACHE_TTL = 60


def get_shared_cache() -> FileBasedCache:
    """یک FileBasedCache مشترک روی دیسک برمی‌گرداند تا همهٔ ورکرهای Gunicorn به آن دسترسی داشته باشند."""
    global _CACHE_INSTANCE
    if _CACHE_INSTANCE is None:
        cache_dir = getattr(
            settings,
            "WINDIRECT_SHARED_CACHE_DIR",
            os.path.join(tempfile.gettempdir(), "winjob_windirect_cache"),
        )
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        _CACHE_INSTANCE = FileBasedCache(
            str(cache_dir),
            {"TIMEOUT": POSTS_CACHE_TTL, "OPTIONS": {"MAX_ENTRIES": 5000}},
        )
    return _CACHE_INSTANCE


def reset_shared_cache_instance() -> None:
    """برای بازنشانی نمونهٔ کش در تست‌های خودکار."""
    global _CACHE_INSTANCE
    _CACHE_INSTANCE = None


# ==================== کش لیست پست‌های اینستاگرام ====================


def posts_cache_key(account_id: str) -> str:
    return f"direct:instagram_posts:{account_id}"


def get_posts_cache(account_id: str) -> Optional[dict[str, Any]]:
    return get_shared_cache().get(posts_cache_key(account_id))


def set_posts_cache(account_id: str, value: dict[str, Any], timeout: int = POSTS_CACHE_TTL) -> None:
    get_shared_cache().set(posts_cache_key(account_id), value, timeout=timeout)


def clear_posts_cache(account_id: str) -> None:
    get_shared_cache().delete(posts_cache_key(account_id))


# ==================== کش لیست استوری‌های فعال اینستاگرام ====================


def stories_cache_key(account_id: str) -> str:
    return f"direct:instagram_stories:{account_id}"


def get_stories_cache(account_id: str) -> Optional[dict[str, Any]]:
    return get_shared_cache().get(stories_cache_key(account_id))


def set_stories_cache(account_id: str, value: dict[str, Any], timeout: int = POSTS_CACHE_TTL) -> None:
    get_shared_cache().set(stories_cache_key(account_id), value, timeout=timeout)


def clear_stories_cache(account_id: str) -> None:
    get_shared_cache().delete(stories_cache_key(account_id))


# ==================== کش کوتاه‌مدت متادیتای پیج‌های BoxAPI ====================


def get_boxapi_accounts_cache() -> Optional[dict[str, dict[str, Any]]]:
    return get_shared_cache().get(BOXAPI_ACCOUNTS_CACHE_KEY)


def set_boxapi_accounts_cache(
    accounts_map: dict[str, dict[str, Any]],
    timeout: int = BOXAPI_ACCOUNTS_CACHE_TTL,
) -> None:
    get_shared_cache().set(BOXAPI_ACCOUNTS_CACHE_KEY, accounts_map, timeout=timeout)


def clear_boxapi_accounts_cache() -> None:
    get_shared_cache().delete(BOXAPI_ACCOUNTS_CACHE_KEY)


# ==================== Idempotency رویدادهای وبهوک ====================


def _event_dedup_key(event_id: str) -> str:
    return f"direct:webhook_event:{event_id}"


def claim_webhook_event(event_id: str, timeout: int = WEBHOOK_EVENT_DEDUP_TTL) -> bool:
    """
    تلاش اتمیک برای ثبت شناسهٔ رویداد وبهوک.

    Returns:
        True اگر رویداد جدید است و باید پردازش شود؛
        False اگر قبلاً ثبت/پردازش شده (Retry تکراری).
    """
    if not event_id:
        return True
    return bool(get_shared_cache().add(_event_dedup_key(event_id), "1", timeout=timeout))


# ==================== صف زنجیره‌ای ارسال مرتب پیام‌های دایرکت ====================

DM_SEQUENCE_QUEUE_TTL = 180


def _dm_sequence_key(account_id: str, recipient_id: str) -> str:
    return f"direct:dm_seq:{account_id}:{recipient_id}"


def set_dm_sequence_queue(
    account_id: str,
    recipient_id: str,
    steps: list[dict[str, Any]],
    timeout: int = DM_SEQUENCE_QUEUE_TTL,
) -> None:
    """بقیه پیام‌های یک توالی را برای ارسال مرحله‌به‌مرحله پس از تأیید وبهوک ذخیره می‌کند."""
    key = _dm_sequence_key(account_id, recipient_id)
    if not steps:
        get_shared_cache().delete(key)
        return
    get_shared_cache().set(key, list(steps), timeout=timeout)


def pop_next_dm_sequence_step(account_id: str, recipient_id: str) -> Optional[dict[str, Any]]:
    """قدم بعدی توالی را از صف برمی‌دارد و بقیه را نگه می‌دارد."""
    key = _dm_sequence_key(account_id, recipient_id)
    cache = get_shared_cache()
    steps = cache.get(key)
    if not isinstance(steps, list) or not steps:
        return None
    next_step = steps[0]
    remaining = steps[1:]
    if remaining:
        cache.set(key, remaining, timeout=DM_SEQUENCE_QUEUE_TTL)
    else:
        cache.delete(key)
    return next_step


def clear_dm_sequence_queue(account_id: str, recipient_id: str) -> None:
    get_shared_cache().delete(_dm_sequence_key(account_id, recipient_id))


# ==================== کش موقت جلسات فرم هوشمند (حالت فقط تکمیل‌شده) ====================


def _form_draft_key(connection_id: int, sender_id: str) -> str:
    return f"direct:form_draft:{connection_id}:{sender_id}"


def get_form_draft(connection_id: int, sender_id: str) -> Optional[dict[str, Any]]:
    return get_shared_cache().get(_form_draft_key(connection_id, sender_id))


def set_form_draft(
    connection_id: int,
    sender_id: str,
    draft: dict[str, Any],
    timeout: int = 3600,
) -> None:
    get_shared_cache().set(_form_draft_key(connection_id, sender_id), draft, timeout=max(60, int(timeout)))


def clear_form_draft(connection_id: int, sender_id: str) -> None:
    get_shared_cache().delete(_form_draft_key(connection_id, sender_id))


# ==================== کش هشدار خطاهای جدی متا برای هر پیج (پنجره ۷ روزه) ====================


def _page_meta_alert_key(account_id: str) -> str:
    return f"direct:meta_alert:{account_id}"


def get_page_meta_alert(account_id: str) -> Optional[dict[str, Any]]:
    if not account_id:
        return None
    return get_shared_cache().get(_page_meta_alert_key(str(account_id)))


def set_page_meta_alert(
    account_id: str,
    alert_data: dict[str, Any],
    timeout: int = META_ERROR_ALERT_TTL,
) -> None:
    if not account_id:
        return
    key = _page_meta_alert_key(str(account_id))
    existing = get_shared_cache().get(key)
    count = int((existing or {}).get("count", 0)) + 1
    payload = {**alert_data, "count": count}
    get_shared_cache().set(key, payload, timeout=timeout)


def clear_page_meta_alert(account_id: str) -> None:
    if not account_id:
        return
    get_shared_cache().delete(_page_meta_alert_key(str(account_id)))
