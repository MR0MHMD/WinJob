"""سرویس‌های مدیریت اتصال رسمی پیج‌های اینستاگرام، همگام‌سازی با BoxAPI و دانلود پروکسی‌شدهٔ آواتار."""

from __future__ import annotations

import logging
from typing import Any, Optional

import requests
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from product.direct.common import boxapi
from product.direct.common.cache_store import (
    clear_boxapi_accounts_cache,
    get_boxapi_accounts_cache,
    set_boxapi_accounts_cache,
)
from product.direct.constants import BOXAPI_DEFAULT_TIMEOUT
from product.direct.subscriptions.models import SubscriptionAccount
from product.direct.subscriptions.services import account_for, current_period
from .models import InstagramConnection

logger = logging.getLogger(__name__)

_AVATAR_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
}


def _get_media_proxies() -> Optional[dict[str, str]]:
    """
    پروکسی محلی پروژه (Xray/SOCKS در product.forward) را برای دانلود عکس از CDN اینستاگرام روی سرور ایران برمی‌گرداند.
    """
    try:
        from product.forward.messengers.telegram_proxy import (
            ensure_telegram_proxy,
            get_telegram_proxies,
        )

        proxies = get_telegram_proxies()
        if proxies:
            ensure_telegram_proxy()
            return proxies
    except Exception as exc:
        logger.warning("Could not initialize proxy for Instagram avatar download: %s", exc)
    return None


def active_connections_count(user, *, exclude_account_id: str | None = None) -> int:
    """تعداد پیج‌های رسمی متصل فعلی کاربر را محاسبه می‌کند."""
    qs = InstagramConnection.objects.filter(
        owner=user,
        status=InstagramConnection.Status.CONNECTED,
    )
    if exclude_account_id:
        qs = qs.exclude(instagram_user_id=exclude_account_id)
    return qs.count()


@transaction.atomic
def connect_official_account(user, *, account_id: str, username: str) -> tuple[InstagramConnection, bool]:
    """
    اتصال رسمی پیج دریافتی از callback BoxAPI را با قفل حساب و کنترل سقف پیج ثبت یا به‌روزرسانی می‌کند.
    """
    account_for(user)
    SubscriptionAccount.objects.select_for_update().get(user=user)

    period = current_period(user)
    if period is None:
        raise ValidationError("ابتدا دورهٔ رایگان یا اشتراک وین دایرکت را فعال کنید.")

    duplicate = (
        InstagramConnection.objects.filter(instagram_user_id=account_id)
        .exclude(owner=user)
        .exists()
    )
    if duplicate:
        raise ValidationError("این حساب اینستاگرام قبلاً در سیستم توسط کاربر دیگری ثبت شده است.")

    max_pages = int(period.capabilities.get("max_pages", 0))
    if active_connections_count(user, exclude_account_id=account_id) >= max_pages:
        raise ValidationError(
            "به سقف پیج‌های اشتراک رسیده‌اید؛ یک پیج را قطع کنید یا پلن را ارتقا دهید."
        )

    clean_username = username.strip().lstrip("@").lower()
    connection, created = InstagramConnection.objects.update_or_create(
        owner=user,
        instagram_user_id=account_id,
        defaults={
            "username": clean_username,
            "status": InstagramConnection.Status.CONNECTED,
        },
    )
    return connection, created


def download_and_save_profile_picture(connection: InstagramConnection, pic_url: str) -> bool:
    """
    تصویر پروفایل پیج را (از طریق پروکسی پروژه در سرور ایران) دانلود و در فضای ذخیره‌سازی نگه می‌دارد
    تا لینک موقت CDN اینستاگرام منقضی نشود و برای کاربران ایرانی بدون فیلترشکن نمایش داده شود.
    """
    if not pic_url:
        return False

    proxies = _get_media_proxies()
    response = None

    try:
        response = requests.get(
            pic_url,
            headers=_AVATAR_HEADERS,
            proxies=proxies,
            timeout=BOXAPI_DEFAULT_TIMEOUT,
        )
        response.raise_for_status()
    except requests.exceptions.RequestException as exc:
        if proxies:
            logger.warning(
                "Avatar download via proxy failed for @%s (%s); trying direct fallback.",
                connection.username,
                exc,
            )
            try:
                response = requests.get(
                    pic_url,
                    headers=_AVATAR_HEADERS,
                    timeout=BOXAPI_DEFAULT_TIMEOUT,
                )
                response.raise_for_status()
            except requests.exceptions.RequestException:
                logger.exception("Direct avatar download also failed for @%s", connection.username)
                return False
        else:
            logger.exception("Failed to download profile picture for @%s", connection.username)
            return False

    content_type = (response.headers.get("Content-Type") or "").lower()
    if not response.content or ("image" not in content_type and len(response.content) < 200):
        logger.warning(
            "Unexpected non-image avatar response for @%s | content_type=%s | bytes=%s",
            connection.username,
            content_type,
            len(response.content or b""),
        )
        return False

    ext = "png" if "png" in content_type else ("webp" if "webp" in content_type else "jpg")
    try:
        connection.profile_picture.save(
            f"{connection.username}_{connection.pk}.{ext}",
            ContentFile(response.content),
            save=True,
        )
        return True
    except Exception:
        logger.exception("Failed to save profile picture to storage for @%s", connection.username)
        return False


def _load_boxapi_accounts_map(*, force_refresh: bool = False) -> dict[str, dict[str, Any]]:
    """
    فهرست پیج‌های ثبت‌شده زیر کلید BoxAPI را به شکل نقشهٔ {account_id: item} می‌خواند.
    فقط برای همگام‌سازی رکوردهای متعلق به خود کاربر استفاده می‌شود و هرگز رکورد جدیدی ایجاد نمی‌کند.
    """
    if not force_refresh:
        cached = get_boxapi_accounts_cache()
        if isinstance(cached, dict):
            return cached

    accounts_map: dict[str, dict[str, Any]] = {}
    page = 1
    max_pages_guard = 30

    while page <= max_pages_guard:
        resp = boxapi.get_accounts(page=page)
        if not resp or not resp.get("success"):
            break

        items = resp.get("data") or []
        if not isinstance(items, list):
            break

        for item in items:
            if isinstance(item, dict) and item.get("id"):
                accounts_map[str(item["id"])] = item

        pagination = resp.get("pagination") or {}
        last_page = int(pagination.get("last_page") or 1)
        if page >= last_page:
            break
        page += 1

    if accounts_map:
        set_boxapi_accounts_cache(accounts_map)
    return accounts_map


def _parse_iso_datetime(raw_value: Optional[str]):
    if not raw_value:
        return None
    parsed = parse_datetime(str(raw_value))
    if parsed is None:
        return None
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed


def _apply_boxapi_metadata(
    connection: InstagramConnection,
    meta: dict[str, Any],
    *,
    force_refresh_avatar: bool = False,
) -> bool:
    """متادیتای BoxAPI (expires_at، username و profile_photo) را روی پیج مشخص‌شده اعمال می‌کند."""
    update_fields: list[str] = []

    remote_username = (meta.get("username") or "").strip().lstrip("@").lower()
    if remote_username and remote_username != connection.username:
        connection.username = remote_username
        update_fields.append("username")

    expires_at = _parse_iso_datetime(meta.get("expires_at"))
    if expires_at is not None:
        connection.token_expires_at = expires_at
        connection.token_refreshed_at = timezone.now()
        update_fields.extend(["token_expires_at", "token_refreshed_at"])

    if update_fields:
        connection.save(update_fields=update_fields + ["updated_at"])

    photo_url = (meta.get("profile_photo") or "").strip()
    avatar_updated = False
    if photo_url and (force_refresh_avatar or not connection.profile_picture):
        avatar_updated = download_and_save_profile_picture(connection, photo_url)

    return bool(update_fields or avatar_updated)


def sync_connection_from_boxapi(
    connection: InstagramConnection,
    *,
    force_refresh_avatar: bool = False,
    force_refresh_cache: bool = False,
) -> bool:
    """فقط اطلاعات همین یک پیج را از BoxAPI همگام‌سازی می‌کند."""
    if not connection.instagram_user_id or connection.instagram_user_id.startswith("sim_"):
        return False

    if force_refresh_cache:
        clear_boxapi_accounts_cache()

    accounts_map = _load_boxapi_accounts_map(force_refresh=force_refresh_cache)
    meta = accounts_map.get(str(connection.instagram_user_id))
    if not meta and not force_refresh_cache:
        accounts_map = _load_boxapi_accounts_map(force_refresh=True)
        meta = accounts_map.get(str(connection.instagram_user_id))

    if not meta:
        logger.info("BoxAPI sync: account_id=%s not found in /service/accounts", connection.instagram_user_id)
        return False

    return _apply_boxapi_metadata(connection, meta, force_refresh_avatar=force_refresh_avatar)


def sync_user_connections_from_boxapi(user, *, force_refresh_avatar: bool = True) -> int:
    """تنها پیج‌های رسمی متعلق به همین کاربر را از BoxAPI به‌روزرسانی می‌کند (ایزولاسیون کامل کاربران)."""
    user_connections = list(
        InstagramConnection.objects.filter(
            owner=user,
            status=InstagramConnection.Status.CONNECTED,
        ).exclude(instagram_user_id__isnull=True)
    )
    if not user_connections:
        return 0

    accounts_map = _load_boxapi_accounts_map(force_refresh=True)
    synced = 0
    for conn in user_connections:
        meta = accounts_map.get(str(conn.instagram_user_id))
        if meta and _apply_boxapi_metadata(conn, meta, force_refresh_avatar=force_refresh_avatar):
            synced += 1
    return synced

def disconnect_expired_subscription_connections(*, dry_run: bool = False) -> dict[str, Any]:
    """
    پیج‌های متصل (CONNECTED) کاربرانی را که اشتراک فعال (current_period) ندارند شناسایی می‌کند،
    از BoxAPI حذف می‌نماید (تا جایگاهشان آزاد شود) و وضعیتشان را در دیتابیس DISCONNECTED می‌گذارد
    (بدون حذف قوانین پاسخ هوشمند، ویترین‌ها و فرم‌های کاربر).
    """
    now = timezone.now()
    connected = list(
        InstagramConnection.objects.filter(status=InstagramConnection.Status.CONNECTED)
        .exclude(instagram_user_id__isnull=True)
        .select_related("owner")
        .order_by("owner_id", "pk")
    )

    owner_active_cache: dict[int, bool] = {}
    expired_conns: list[InstagramConnection] = []
    for conn in connected:
        oid = conn.owner_id
        if oid not in owner_active_cache:
            owner_active_cache[oid] = current_period(conn.owner, now=now) is not None
        if not owner_active_cache[oid]:
            expired_conns.append(conn)

    usernames = [c.username for c in expired_conns]
    if dry_run or not expired_conns:
        return {
            "checked_pages": len(connected),
            "expired_pages": len(expired_conns),
            "disconnected": 0,
            "failed_remote": 0,
            "usernames": usernames,
            "dry_run": dry_run,
        }

    disconnected = 0
    failed_remote = 0
    for conn in expired_conns:
        if conn.instagram_user_id and not conn.instagram_user_id.startswith("sim_"):
            removed = boxapi.delete_account(conn.instagram_user_id)
            if not removed:
                fallback = boxapi.set_account_active(conn.instagram_user_id, False)
                if not fallback:
                    failed_remote += 1
        conn.status = InstagramConnection.Status.DISCONNECTED
        conn.save(update_fields=["status", "updated_at"])
        disconnected += 1

    clear_boxapi_accounts_cache()
    return {
        "checked_pages": len(connected),
        "expired_pages": len(expired_conns),
        "disconnected": disconnected,
        "failed_remote": failed_remote,
        "usernames": usernames,
        "dry_run": False,
    }
