"""هندلر رویدادهای کامنت ورودی از وبهوک BoxAPI."""

from __future__ import annotations

import logging
from typing import Any

from product.direct.connections.models import InstagramConnection

logger = logging.getLogger(__name__)


def handle_comment_event(payload: dict[str, Any]) -> bool:
    """رویداد کامنت جدید را اعتبارسنجی کرده و به موتور کامنت هوشمند تحویل می‌دهد."""
    from product.direct.automations.services import process_real_comment

    account_id = payload.get("account_id")
    data = payload.get("data") or {}
    comment_id = data.get("id")
    media_id = (data.get("media") or {}).get("id")
    text = data.get("text", "")
    author = data.get("from") or {}
    username = (author.get("username") or "").strip()
    customer_id = str(author.get("id") or "").strip()

    if not account_id or not comment_id or not media_id or not text:
        logger.debug("Skipping incomplete comment event | account_id=%s comment_id=%s", account_id, comment_id)
        return False

    connection = InstagramConnection.objects.filter(instagram_user_id=account_id).first()
    if not connection:
        logger.info("Comment event ignored: unknown account_id=%s", account_id)
        return False

    if connection.status != InstagramConnection.Status.CONNECTED:
        logger.info("Comment event ignored: connection @%s is %s", connection.username, connection.status)
        return False

    # جلوگیری از لوپ پاسخ به کامنت خود پیج (مقایسه هم با شناسه و هم با نام کاربری)
    if (customer_id and customer_id == str(account_id)) or (
        username and username.lower() == (connection.username or "").strip().lower()
    ):
        logger.debug("Skipping self-comment on @%s | comment_id=%s", connection.username, comment_id)
        return False

    try:
        process_real_comment(
            connection=connection,
            comment_id=comment_id,
            media_id=media_id,
            text=text,
            username=username,
            customer_id=customer_id,
        )
        return True
    except Exception:
        logger.exception("process_real_comment failed | @%s | comment_id=%s", connection.username, comment_id)
        return False
