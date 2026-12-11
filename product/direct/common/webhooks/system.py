"""هندلرهای سیستمی و اکشن‌های آسنکرون BoxAPI (پروفایل، فالوور و کنترل دسته، لیست پست‌ها و کال‌بک اکشن‌ها)."""

from __future__ import annotations

import logging
from typing import Any

from django.utils import timezone

from payment.constants import WINDIRECT_FOLLOWER_PRO_THRESHOLD, WINDIRECT_MISMATCH_PENALTY
from product.direct.common import boxapi
from product.direct.common.cache_store import (
    clear_boxapi_accounts_cache,
    set_page_meta_alert,
    set_posts_cache,
    set_stories_cache,
)
from product.direct.common.safety import analyze_meta_error
from product.direct.connections.models import InstagramConnection
from product.direct.connections.services import download_and_save_profile_picture
from product.direct.subscriptions.services import (
    account_for,
    current_period,
    period_page_quotas,
)

logger = logging.getLogger(__name__)


def _enforce_initial_follower_tier(connection: InstagramConnection, followers_count: int) -> bool:
    """
    کنترل دسته فالوور در اولین همگام‌سازی پیج پس از اتصال:
    - در دورهٔ آزمایشی ۷ روزه محدودیت فالوور اعمال نمی‌شود.
    - رشد فالوور در طول دورهٔ فعال (وقتی پیج قبلاً همگام‌سازی شده) هرگز باعث قطع پیج نمی‌شود.
    - اگر پیج بالای ۳۰٬۰۰۰ فالوور (حرفه‌ای) باشد و کاربر ظرفیت حرفه‌ای خالی نداشته باشد:
      ۱) پیج فوراً از BoxAPI حذف می‌شود تا هزینهٔ روزانه نیندازد.
      ۲) وضعیت پیج در دیتابیس DISCONNECTED می‌شود.
      ۳) جریمهٔ زیرساخت ۲۰٬۰۰۰ تومان روی SubscriptionAccount ثبت می‌شود تا در ارتقای بعدی دریافت شود.
    """
    if followers_count <= WINDIRECT_FOLLOWER_PRO_THRESHOLD:
        return True

    period = current_period(connection.owner)
    quotas = period_page_quotas(period)
    if quotas["is_trial"]:
        return True

    connected_pro_count = InstagramConnection.objects.filter(
        owner=connection.owner,
        status=InstagramConnection.Status.CONNECTED,
        follower_tier=InstagramConnection.FollowerTier.PRO,
    ).count()

    if connected_pro_count <= quotas["pro_pages"]:
        return True

    # ظرفیت حرفه‌ای کافی نیست → حذف فوری از BoxAPI و ثبت جریمه ۲۰٬۰۰۰ تومانی
    logger.warning(
        "Follower tier mismatch | @%s | followers=%s | allowed_pro=%s | connected_pro=%s",
        connection.username,
        followers_count,
        quotas["pro_pages"],
        connected_pro_count,
    )
    if connection.instagram_user_id and not connection.instagram_user_id.startswith("sim_"):
        if not boxapi.delete_account(connection.instagram_user_id):
            boxapi.set_account_active(connection.instagram_user_id, False)
        clear_boxapi_accounts_cache()

    connection.status = InstagramConnection.Status.DISCONNECTED
    connection.save(update_fields=["status", "updated_at"])

    account = account_for(connection.owner)
    if account.pending_mismatch_penalty < WINDIRECT_MISMATCH_PENALTY:
        account.pending_mismatch_penalty = WINDIRECT_MISMATCH_PENALTY
        account.save(update_fields=["pending_mismatch_penalty"])
    return False


def handle_get_profile(payload: dict[str, Any]) -> bool:
    """پاسخ آسنکرون get_profile را دریافت، تعداد فالوور/دسته و عکس پروفایل را ذخیره و ظرفیت فالوور را کنترل می‌کند."""
    data = payload.get("data") or {}
    req_obj = data.get("request") if isinstance(data.get("request"), dict) else {}
    result = data.get("result") if isinstance(data.get("result"), dict) else data

    account_id = (
        payload.get("account_id")
        or data.get("account_id")
        or req_obj.get("account_id")
        or result.get("account_id")
        or result.get("ig_id")
    )
    if not account_id:
        logger.debug("get_profile webhook missing account_id")
        return False

    connection = InstagramConnection.objects.filter(instagram_user_id=str(account_id)).first()
    if not connection:
        logger.info("get_profile webhook: connection not found for account_id=%s", account_id)
        return False

    was_first_sync = connection.followers_synced_at is None
    update_fields: list[str] = []

    remote_username = (result.get("username") or "").strip().lstrip("@").lower()
    if remote_username and remote_username != connection.username:
        connection.username = remote_username
        update_fields.append("username")

    raw_followers = result.get("followers_count")
    if raw_followers is None:
        raw_followers = result.get("follower_count")
    followers_int = None
    if raw_followers is not None:
        try:
            followers_int = max(0, int(raw_followers))
            connection.followers_count = followers_int
            connection.follower_tier = (
                InstagramConnection.FollowerTier.PRO
                if followers_int > WINDIRECT_FOLLOWER_PRO_THRESHOLD
                else InstagramConnection.FollowerTier.ECONOMY
            )
            update_fields.extend(["followers_count", "follower_tier"])
        except (TypeError, ValueError):
            pass

    raw_media = result.get("media_count")
    if raw_media is not None:
        try:
            connection.media_count = max(0, int(raw_media))
            update_fields.append("media_count")
        except (TypeError, ValueError):
            pass

    connection.followers_synced_at = timezone.now()
    update_fields.append("followers_synced_at")
    connection.save(update_fields=list(dict.fromkeys(update_fields)) + ["updated_at"])

    # کنترل عدم تطابق فالوور فقط در اولین همگام‌سازی پس از اتصال (ارفاق رشد وسط دوره حفظ می‌شود)
    if (
        was_first_sync
        and followers_int is not None
        and connection.status == InstagramConnection.Status.CONNECTED
    ):
        _enforce_initial_follower_tier(connection, followers_int)

    profile_pic = (
        result.get("profile_picture_url")
        or result.get("profile_pic_url_hd")
        or result.get("profile_pic_url")
        or result.get("profile_pic")
    )
    if profile_pic:
        download_and_save_profile_picture(connection, profile_pic)

    return True


def handle_list_posts(payload: dict[str, Any]) -> bool:
    """پاسخ آسنکرون list_posts را در کش اشتراکی بین ورکرها ذخیره می‌کند."""
    data = payload.get("data") or {}
    account_id = payload.get("account_id") or data.get("account_id")
    if not account_id:
        logger.warning("list_posts webhook missing account_id")
        return False

    if data.get("success") is False:
        set_posts_cache(
            account_id,
            {
                "status": "failed",
                "message": str(data.get("error") or "دریافت لیست پست‌ها ناموفق بود."),
                "fetched_at": timezone.now().isoformat(),
            },
        )
        return False

    result = data.get("result") or {}
    posts = result.get("data", []) if isinstance(result, dict) else []
    if not isinstance(posts, list):
        posts = []

    set_posts_cache(
        account_id,
        {
            "status": "ready",
            "posts": posts,
            "fetched_at": timezone.now().isoformat(),
        },
    )
    logger.info("Cached %s Instagram posts for account_id=%s", len(posts), account_id)
    return True


def handle_list_stories(payload: dict[str, Any]) -> bool:
    """پاسخ آسنکرون list_stories را در کش اشتراکی بین ورکرها ذخیره می‌کند."""
    data = payload.get("data") or {}
    account_id = payload.get("account_id") or data.get("account_id")
    if not account_id:
        logger.warning("list_stories webhook missing account_id")
        return False

    if data.get("success") is False:
        set_stories_cache(
            account_id,
            {
                "status": "failed",
                "message": str(data.get("error") or "دریافت لیست استوری‌ها ناموفق بود."),
                "fetched_at": timezone.now().isoformat(),
            },
        )
        return False

    result = data.get("result") or {}
    stories = result.get("data", []) if isinstance(result, dict) else []
    if not isinstance(stories, list):
        stories = []

    set_stories_cache(
        account_id,
        {
            "status": "ready",
            "stories": stories,
            "fetched_at": timezone.now().isoformat(),
        },
    )
    logger.info("Cached %s Instagram stories for account_id=%s", len(stories), account_id)
    return True


def handle_action_callback(payload: dict[str, Any], action: str) -> bool:
    """تأییدیهٔ اجرای اکشن‌های خروجی BoxAPI را ثبت می‌کند، خطاهای جدی متا را هشدار می‌دهد و صف دایرکت را پیش می‌برد."""
    data = payload.get("data") or {}
    req_obj = data.get("request") if isinstance(data.get("request"), dict) else {}
    res_obj = data.get("result") if isinstance(data.get("result"), dict) else {}
    account_id = str(
        payload.get("account_id")
        or data.get("account_id")
        or req_obj.get("account_id")
        or ""
    ).strip()

    success = data.get("success")
    if success is False:
        err_obj = data.get("error") or res_obj.get("error")
        logger.warning(
            "BoxAPI action callback failed | action=%s | account_id=%s | event_id=%s | error=%s",
            action,
            account_id,
            payload.get("event_id"),
            err_obj,
        )
        meta_alert = analyze_meta_error(err_obj)
        if meta_alert and account_id:
            set_page_meta_alert(
                account_id,
                {
                    **meta_alert,
                    "action": action,
                    "detected_at": timezone.now().isoformat(),
                },
            )
    else:
        logger.debug("BoxAPI action callback ok | action=%s | event_id=%s", action, payload.get("event_id"))

    if action in ("send_message", "send_generic_template", "send_media"):
        recipient_id = str(
            req_obj.get("recipient_id")
            or res_obj.get("recipient_id")
            or data.get("recipient_id")
            or ""
        ).strip()
        if account_id and recipient_id:
            from product.direct.automations.services import advance_dm_sequence

            advance_dm_sequence(account_id=account_id, recipient_id=recipient_id)
    return True
