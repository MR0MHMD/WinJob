"""ویوهای جریان اتصال رسمی اینستاگرام (OAuth) با مقیاس‌دهی خودکار سقف پیج و همگام‌سازی سبک get_profile."""

from __future__ import annotations

from datetime import timedelta
import logging
import urllib.parse

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.utils import timezone

from product.direct.common.boxapi import (
    ensure_page_slot_available,
    get_profile,
    get_service_info,
)
from product.direct.common.cache_store import clear_page_meta_alert
from product.direct.connections.services import (
    active_connections_count,
    connect_official_account,
)
from product.direct.subscriptions.services import current_period

logger = logging.getLogger(__name__)


def _append_query_param(url: str, key: str, value: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    query = [(k, v) for k, v in query if k != key]
    query.append((key, value))
    return urllib.parse.urlunsplit(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            urllib.parse.urlencode(query),
            parsed.fragment,
        )
    )


@login_required(login_url="accounts:login")
def instagram_connect(request):
    """پس از اطمینان از وجود جایگاه در سرور ابری، کاربر را به لینک ورود رسمی اینستاگرام هدایت می‌کند."""
    if not getattr(settings, "BOXAPI_API_KEY", "").strip():
        messages.error(request, "تنظیمات اتصال رسمی اینستاگرام روی سرور کامل نیست.")
        return redirect("direct:connections")

    period = current_period(request.user)
    if period is None:
        messages.error(request, "ابتدا دورهٔ رایگان یا اشتراک وین دایرکت را فعال کنید.")
        return redirect("direct:plans")

    max_pages = int(period.capabilities.get("max_pages", 0))
    if active_connections_count(request.user) >= max_pages:
        messages.error(request, "به سقف پیج‌های اشتراک رسیده‌اید.")
        return redirect("direct:connections")

    slot_res = ensure_page_slot_available()
    if not slot_res.get("ok"):
        logger.error(
            "Failed to ensure page slot before OAuth | user_id=%s | code=%s | message=%s",
            request.user.pk,
            slot_res.get("code"),
            slot_res.get("message"),
        )
        messages.error(
            request,
            "ظرفیت اتصال پیج در سرور ابری موقتاً تکمیل است؛ لطفاً لحظاتی دیگر دوباره تلاش کنید یا با پشتیبانی تماس بگیرید.",
        )
        return redirect("direct:connections")

    service_info = get_service_info()
    if not service_info:
        messages.error(request, "اتصال به سرور ابری برقرار نشد. لطفاً لحظاتی دیگر دوباره تلاش کنید.")
        return redirect("direct:connections")

    oauth_url = (
        (service_info.get("data") or {}).get("instagram_oauth_url")
        or service_info.get("instagram_oauth_url")
    )
    if not oauth_url:
        logger.error("Service info response missing instagram_oauth_url")
        messages.error(request, "لینک ورود رسمی اینستاگرام از سرور ابری دریافت نشد.")
        return redirect("direct:connections")

    target_url = _append_query_param(oauth_url, "id", str(request.user.pk))
    return redirect(target_url)


@login_required(login_url="accounts:login")
def instagram_callback(request):
    """بازگشت کاربر از لاگین رسمی اینستاگرام، ثبت پیج و فراخوانی سبک get_profile برای فالوور و آواتار."""
    status = request.GET.get("status")
    username = (request.GET.get("username") or "").strip()
    account_id = (request.GET.get("account_id") or "").strip()
    user_id = request.GET.get("id")

    if status != "success" or not username or not account_id:
        messages.error(request, "اتصال به اینستاگرام ناموفق بود یا لغو شد.")
        return redirect("direct:connections")

    if user_id and str(user_id) != str(request.user.pk):
        logger.warning(
            "OAuth callback user mismatch | got=%s expected=%s",
            user_id,
            request.user.pk,
        )
        messages.error(request, "درخواست بازگشت نامعتبر است.")
        return redirect("direct:connections")

    try:
        connection, created = connect_official_account(
            request.user,
            account_id=account_id,
            username=username,
        )
    except ValidationError as error:
        msg = error.messages[0] if error.messages else str(error)
        messages.error(request, msg)
        return redirect("direct:connections")

    # ثبت پیش‌فرض اعتبار ۶۰ روزه توکن و درخواست آسنکرون سبک get_profile (فقط همین یک پیج)
    now = timezone.now()
    connection.token_refreshed_at = now
    connection.token_expires_at = now + timedelta(days=60)
    connection.followers_synced_at = None  # تا وبهوک get_profile دسته فالوور را در اولین همگام‌سازی بررسی کند
    connection.save(
        update_fields=["token_refreshed_at", "token_expires_at", "followers_synced_at", "updated_at"]
    )
    clear_page_meta_alert(account_id)
    get_profile(account_id)

    logger.info(
        "Official Instagram connection %s | @%s | user_id=%s",
        "created" if created else "updated",
        connection.username,
        request.user.pk,
    )
    messages.success(
        request,
        f"حساب @{connection.username} با موفقیت متصل شد! برای امنیت کامل پیج، حتماً قبل از ساخت اولین پاسخ هوشمند، راهنمای «سپر ایمنی قوانین متا» در همین صفحه را مطالعه کنید.",
    )
    return redirect("direct:connections")
