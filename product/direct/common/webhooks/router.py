"""مسیریاب مرکزی رویدادهای دریافتی از وبهوک BoxAPI."""

from __future__ import annotations

import logging
from typing import Any

from .comments import handle_comment_event
from .follow import handle_follow_status_event, handle_postback_event
from .messaging import handle_messaging_event
from .system import handle_action_callback, handle_get_profile, handle_list_posts, handle_list_stories

logger = logging.getLogger(__name__)


def _normalize(value: str) -> str:
    return str(value or "").lower().replace("_", "").replace("-", "").replace(".", "").strip()


def route_webhook(payload: dict[str, Any]) -> bool:
    """رویداد وبهوک BoxAPI را بر اساس event_type به هندلر مناسب هدایت می‌کند."""
    event_type = payload.get("event_type", "")
    if not event_type:
        logger.warning("Webhook payload missing event_type")
        return False

    normalized = _normalize(event_type)

    # ۱. رویدادهای اکشن آسنکرون و کال‌بک‌های BoxAPI (باید پیش از comments بررسی شوند)
    if "actionreplycomment" in normalized:
        return handle_action_callback(payload, "reply_comment")
    if "actionprivatereply" in normalized or "actionprivatreply" in normalized:
        return handle_action_callback(payload, "private_reply")
    if "actionsendmessage" in normalized:
        return handle_action_callback(payload, "send_message")
    if "actionsendgenerictemplate" in normalized:
        return handle_action_callback(payload, "send_generic_template")
    if any(
        k in normalized
        for k in (
            "actionsendattachment",
            "actionsendimage",
            "actionsendvideo",
            "actionsendaudio",
            "actionsendfile",
            "actionsendmedia",
        )
    ):
        return handle_action_callback(payload, "send_media")
    if "actionfollowstatus" in normalized:
        return handle_follow_status_event(payload)
    if "actionlistposts" in normalized:
        return handle_list_posts(payload)
    if "actionliststories" in normalized:
        return handle_list_stories(payload)
    if "actiongetprofile" in normalized:
        return handle_get_profile(payload)

    # ۲. رویدادهای دایرکت و postback
    if "messagingpostback" in normalized:
        return handle_postback_event(payload)
    if "messaging" in normalized:
        return handle_messaging_event(payload)

    # ۳. رویدادهای کامنت (کامنت لایو فعلاً غیرفعال است تا روی قوانین پست اجرا نشود)
    if normalized in ("livecomments", "livecomment") or "livecomment" in normalized:
        logger.debug("Ignoring live_comments webhook event (live trigger disabled)")
        return False
    if normalized in ("comments", "comment") or "comment" in normalized:
        return handle_comment_event(payload)

    # ۴. سایر رویدادهای پروفایل و پست‌ها
    if "profile" in normalized:
        return handle_get_profile(payload)
    if "liststor" in normalized or "getstor" in normalized or normalized == "stories":
        return handle_list_stories(payload)
    if "listpost" in normalized or "getpost" in normalized or normalized in ("posts", "media"):
        return handle_list_posts(payload)

    logger.info("Unhandled BoxAPI webhook event_type=%s", event_type)
    return False
