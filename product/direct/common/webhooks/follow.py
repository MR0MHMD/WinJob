"""هندلرهای postback و فالو اجباری (CHECK_FOLLOW_، SEND_CONTENT_ و دکمه‌های تعاملی BTN_TEXT:)."""

from __future__ import annotations

import logging
from typing import Any

from django.db.models import Q
from django.utils import timezone

from product.direct.common.boxapi import get_follow_status, send_message, send_private_reply
from product.direct.connections.models import InstagramConnection
from product.direct.constants import (
    CHECK_FOLLOW_PAYLOAD_PREFIX,
    CONTENT_GATE_PAYLOAD_PREFIX,
    DEFAULT_FOLLOW_BUTTON_TEXT,
    DEFAULT_FOLLOW_PROMPT_TEXT,
    DEFAULT_FOLLOW_REMINDER_TEXT,
    FORM_CANCEL_PAYLOAD,
    INTERACTIVE_BUTTON_PREFIX,
)

logger = logging.getLogger(__name__)


def handle_follow_status_event(payload: dict[str, Any]) -> bool:
    """
    نتیجهٔ آسنکرون بررسی فالو را از وبهوک BoxAPI پردازش می‌کند:
    - اگر پس از کلیک دکمه «فالو کردم» (pending_recheck) فالو تایید شد: چت باز است → همهٔ پیام‌ها مستقیم ارسال می‌شوند.
    - اگر در چک اولیه (pending_initial) فالو تایید شد: ۱ پیام مستقیم، ۲ تا ۵ پیام با پیام آغازگر «دریافت محتوا».
    """
    from product.direct.automations.models import AutomationExecution
    from product.direct.automations.services import (
        send_comment_content_gate,
        send_response_items,
        send_single_comment_item_via_private_reply,
    )

    data = payload.get("data") or {}
    req_data = data.get("request") or {}
    result = data.get("result") or {}

    account_id = req_data.get("account_id") or payload.get("account_id")
    customer_id = str(req_data.get("customer_id") or result.get("customer_id") or "").strip()
    is_following = result.get("is_user_follow_business")

    if not account_id or not customer_id or not data.get("success"):
        return False

    execution = (
        AutomationExecution.objects.filter(
            status=AutomationExecution.Status.FOLLOW_REQUIRED,
            response_payload__customer_id=customer_id,
            response_payload__account_id=account_id,
        )
        .filter(
            Q(response_payload__stage="pending_initial")
            | Q(response_payload__stage="pending_recheck")
        )
        .select_related("automation", "event")
        .order_by("-created_at")
        .first()
    )
    if not execution:
        return False

    rule = execution.automation
    event = execution.event
    current_stage = execution.response_payload.get("stage", "")

    if is_following is True:
        items = rule.get_ordered_response_items()
        if not items:
            return False

        # اگر کاربر قبلاً دکمه «فالو کردم» را زده، چت باز شده → همهٔ پیام‌ها را مستقیم بفرست!
        if current_stage == "pending_recheck":
            ok, sent_results = send_response_items(
                account_id=account_id,
                recipient_id=customer_id,
                items=items,
            )
            execution.status = (
                AutomationExecution.Status.SENT if ok else AutomationExecution.Status.FAILED
            )
            execution.response_payload = {
                **execution.response_payload,
                "stage": "following_verified",
                "is_following": True,
                "items": sent_results,
                "send_success": ok,
            }
            execution.save(update_fields=["status", "response_payload"])
            return True

        # چک اولیه (pending_initial): ۱ پیام مستقیم، چند پیام با پیام آغازگر دریافت محتوا
        if len(items) == 1:
            ok, res_payload = send_single_comment_item_via_private_reply(
                account_id=account_id,
                comment_id=event.external_comment_id,
                recipient_id=customer_id,
                item=items[0],
            )
            execution.status = (
                AutomationExecution.Status.SENT if ok else AutomationExecution.Status.FAILED
            )
            execution.response_payload = {
                **execution.response_payload,
                "stage": "following_verified",
                "is_following": True,
                **res_payload,
            }
            execution.save(update_fields=["status", "response_payload"])
            return True

        ok, gate_payload = send_comment_content_gate(
            account_id=account_id,
            comment_id=event.external_comment_id,
            rule=rule,
            event=event,
        )
        execution.status = (
            AutomationExecution.Status.FOLLOW_REQUIRED if ok else AutomationExecution.Status.FAILED
        )
        execution.response_payload = {
            **execution.response_payload,
            **gate_payload,
            "is_following": True,
            "customer_id": customer_id,
            "account_id": account_id,
        }
        execution.save(update_fields=["status", "response_payload"])
        return True

    if is_following is False:
        button_payload = f"{CHECK_FOLLOW_PAYLOAD_PREFIX}{rule.pk}_{event.pk}"
        button_title = (rule.follow_prompt_button or DEFAULT_FOLLOW_BUTTON_TEXT)[:20]
        buttons = [{"type": "postback", "title": button_title, "payload": button_payload}]

        if current_stage == "pending_recheck":
            ok = send_message(
                account_id=account_id,
                recipient_id=customer_id,
                message=DEFAULT_FOLLOW_REMINDER_TEXT,
                buttons=buttons,
            )
            execution.status = AutomationExecution.Status.FOLLOW_REQUIRED
            execution.response_payload = {
                **execution.response_payload,
                "stage": "pending_recheck",
                "is_following": False,
                "reminder_sent": ok,
            }
            execution.save(update_fields=["status", "response_payload"])
            return True

        follow_text = rule.follow_prompt_text or DEFAULT_FOLLOW_PROMPT_TEXT
        ok = send_private_reply(
            account_id=account_id,
            comment_id=event.external_comment_id,
            message=follow_text,
            buttons=buttons,
        )
        execution.status = (
            AutomationExecution.Status.FOLLOW_REQUIRED if ok else AutomationExecution.Status.FAILED
        )
        execution.response_payload = {
            **execution.response_payload,
            "stage": "follow_prompt_sent",
            "is_following": False,
            "prompt_text": follow_text,
            "button_text": button_title,
            "button_payload": button_payload,
            "send_success": ok,
        }
        execution.save(update_fields=["status", "response_payload"])
        return True

    execution.status = AutomationExecution.Status.FAILED
    execution.response_payload = {
        **execution.response_payload,
        "stage": "unknown",
        "error": "unknown_follow_status",
    }
    execution.save(update_fields=["status", "response_payload"])
    return False


def handle_postback_event(payload: dict[str, Any]) -> bool:
    """
    کلیک کاربر روی دکمه‌های تعاملی (postback) را مدیریت می‌کند:
    ۱) CHECK_FOLLOW_{rule_id}_{event_id} → بررسی مجدد فالو
    ۲) SEND_CONTENT_{rule_id}_{event_id} → ارسال کامل ۱ تا ۵ پیام پس از باز شدن چت
    ۳) BTN_TEXT:... → اجرای پاسخ هوشمند دایرکت بر اساس عنوان دکمه
    """
    from product.direct.automations.models import AutomationExecution
    from product.direct.automations.services import process_real_direct_message, send_response_items

    data = payload.get("data") or {}
    account_id = payload.get("account_id")
    customer_id = str((data.get("sender") or {}).get("id") or "").strip()
    postback = data.get("postback") or {}
    postback_payload = str(postback.get("payload") or "").strip()
    postback_title = str(postback.get("title") or "").strip()

    if not account_id or not customer_id or not postback_payload:
        return False

    # ۰) دکمه انصراف فوری از فرم مکالمه‌ای
    if postback_payload == FORM_CANCEL_PAYLOAD:
        from product.direct.tools.forms_services import cancel_active_form

        connection = InstagramConnection.objects.filter(
            instagram_user_id=account_id,
            status=InstagramConnection.Status.CONNECTED,
        ).first()
        if not connection:
            return False
        return cancel_active_form(connection=connection, sender_id=customer_id)

    # ۳) دکمه تعاملی بدون لینک: عنوان دکمه مثل پیام دایرکت کاربر عمل می‌کند
    if postback_payload.startswith(INTERACTIVE_BUTTON_PREFIX):
        trigger_text = postback_title or postback_payload[len(INTERACTIVE_BUTTON_PREFIX):].strip()
        connection = InstagramConnection.objects.filter(
            instagram_user_id=account_id,
            status=InstagramConnection.Status.CONNECTED,
        ).first()
        if not connection or not trigger_text:
            return False
        event_id = str(payload.get("event_id") or f"pb_{customer_id}_{data.get('timestamp', '')}")
        return process_real_direct_message(
            connection=connection,
            sender_id=customer_id,
            message_id=event_id,
            text=trigger_text,
        )

    # ۲) دکمه «دریافت محتوا» در پاسخ کامنت چندپیامه
    if postback_payload.startswith(CONTENT_GATE_PAYLOAD_PREFIX):
        try:
            parts = postback_payload.split("_")
            rule_id = int(parts[2])
            event_id = int(parts[3])
        except (IndexError, ValueError):
            logger.warning("Malformed SEND_CONTENT postback payload=%s", postback_payload)
            return False

        execution = (
            AutomationExecution.objects.filter(
                automation_id=rule_id,
                event_id=event_id,
            )
            .select_related("automation", "event")
            .order_by("-created_at")
            .first()
        )
        if not execution or execution.status == AutomationExecution.Status.SENT:
            return False

        items = execution.automation.get_ordered_response_items()
        ok, sent_results = send_response_items(
            account_id=account_id,
            recipient_id=customer_id,
            items=items,
        )
        execution.status = (
            AutomationExecution.Status.SENT if ok else AutomationExecution.Status.FAILED
        )
        execution.response_payload = {
            **execution.response_payload,
            "stage": "content_delivered",
            "delivered_at": timezone.now().isoformat(),
            "items": sent_results,
            "send_success": ok,
        }
        execution.save(update_fields=["status", "response_payload"])
        return ok

    # ۱) دکمه «فالو کردم»
    if postback_payload.startswith(CHECK_FOLLOW_PAYLOAD_PREFIX):
        try:
            parts = postback_payload.split("_")
            rule_id = int(parts[2])
            event_id = int(parts[3])
        except (IndexError, ValueError):
            logger.warning("Malformed CHECK_FOLLOW postback payload=%s", postback_payload)
            return False

        execution = (
            AutomationExecution.objects.filter(
                automation_id=rule_id,
                event_id=event_id,
                response_payload__customer_id=customer_id,
            )
            .select_related("automation", "event")
            .order_by("-created_at")
            .first()
        )
        if not execution:
            return False

        execution.response_payload = {
            **execution.response_payload,
            "stage": "pending_recheck",
            "postback_received_at": timezone.now().isoformat(),
        }
        execution.save(update_fields=["response_payload"])
        return get_follow_status(account_id=account_id, customer_id=customer_id)

    return False
