"""هندلر رویدادهای دایرکت و ریپلای استوری ورودی (messaging) از وبهوک BoxAPI."""

from __future__ import annotations

import logging
from typing import Any

from product.direct.connections.models import InstagramConnection

logger = logging.getLogger(__name__)


def extract_messaging_items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """
    پیام‌های دایرکت را از هر دو فرمت رایج وبهوک BoxAPI استخراج می‌کند:
    - حالت آرایه‌ای: data.messaging = [{sender, recipient, message, ...}]
    - حالت مسطح: data = {sender, recipient, message, ...}
    """
    data = payload.get("data") or {}
    if isinstance(data.get("messaging"), list):
        return [item for item in data["messaging"] if isinstance(item, dict)]
    if data.get("sender") and (data.get("message") or data.get("postback")):
        return [data]
    return []


def handle_messaging_event(payload: dict[str, Any]) -> bool:
    """
    پیام‌های ورودی messaging را تفکیک می‌کند:
    - postback → handle_postback_event
    - message.reply_to.story → فقط قوانین ریپلای استوری (بدون افتادن روی دایرکت عادی)
    - سایر پیام‌های متنی → فقط قوانین دایرکت عادی
    """
    from product.direct.automations.services import (
        process_real_direct_message,
        process_real_story_reply,
    )
    from product.direct.common.webhooks.follow import handle_postback_event

    account_id = payload.get("account_id")
    if not account_id:
        return False

    items = extract_messaging_items(payload)
    if not items:
        return False

    connection = InstagramConnection.objects.filter(
        instagram_user_id=account_id,
        status=InstagramConnection.Status.CONNECTED,
    ).first()
    if not connection:
        return False

    processed = False
    for item in items:
        if item.get("postback"):
            sub_payload = {**payload, "data": item}
            if handle_postback_event(sub_payload):
                processed = True
            continue

        message = item.get("message") or {}
        if message.get("is_echo"):
            logger.debug("Skipping echo DM on @%s | mid=%s", connection.username, message.get("mid"))
            continue

        sender_id = str((item.get("sender") or {}).get("id") or "").strip()
        text = str(message.get("text") or "").strip()
        mid = str(message.get("mid") or payload.get("event_id") or "").strip()
        if not sender_id or not text:
            continue

        reply_to = message.get("reply_to") or {}
        story_obj = reply_to.get("story") if isinstance(reply_to, dict) else None
        if isinstance(story_obj, dict) and (story_obj.get("id") or story_obj.get("url")):
            story_id = str(story_obj.get("id") or "").strip()
            story_url = str(story_obj.get("url") or "").strip()
            if process_real_story_reply(
                connection=connection,
                sender_id=sender_id,
                message_id=mid,
                text=text,
                story_id=story_id,
                story_url=story_url,
            ):
                processed = True
            continue

        from product.direct.tools.forms_services import handle_active_form_reply

        if handle_active_form_reply(connection=connection, sender_id=sender_id, text=text):
            processed = True
            continue

        if process_real_direct_message(
            connection=connection,
            sender_id=sender_id,
            message_id=mid,
            text=text,
        ):
            processed = True

    return processed
