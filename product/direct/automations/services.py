"""موتور یکپارچهٔ اجرای پاسخ هوشمند (کامنت پست، کامنت لایو و پیام دایرکت با تا ۵ پیام مرتب‌شده)."""

from __future__ import annotations

import logging
import random
import sys
import time
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from product.direct.automations.models import (
    Automation,
    AutomationExecution,
    AutomationResponseItem,
    IncomingComment,
    IncomingDirectMessage,
)
from product.direct.common.matching import _normalize
from product.direct.common import boxapi
from product.direct.connections.models import InstagramConnection
from product.direct.common.safety import compose_safe_dm_text
from product.direct.constants import (
    CONTENT_GATE_PAYLOAD_PREFIX,
    DEFAULT_FOLLOW_INVITE_TEXT,
    DEFAULT_OPENING_BUTTON_TEXT,
    DEFAULT_OPENING_PROMPT_TEXT,
    INTERACTIVE_BUTTON_PREFIX,
    MAX_BUTTONS_PER_MESSAGE,
)
from product.direct.subscriptions.access import require_connection

logger = logging.getLogger(__name__)

MEDIA_PLACEHOLDER_TEXT = "فایل شما در حال ارسال است... 📎"


# ==================== ابزارهای تطبیق و ساخت دکمه ====================


def _get_dm_safety_suffix(automation: Automation | None) -> tuple[str, bool]:
    """متن دعوت دوستانه به فالو و وضعیت درج برچسب «(پیام خودکار 🤖)» را از قانون استخراج می‌کند."""
    if not automation:
        return "", False
    invite_text = ""
    if getattr(automation, "follow_mode", None) == Automation.FollowMode.INVITE:
        invite_text = (getattr(automation, "follow_invite_text", "") or "").strip() or DEFAULT_FOLLOW_INVITE_TEXT
    append_auto = bool(getattr(automation, "append_auto_label", False))
    return invite_text, append_auto


def _pick_comment_reply(automation: Automation) -> str:
    replies = list(automation.comment_replies.values_list("text", flat=True))
    return random.choice(replies) if replies else ""


def _build_comment_payload(automation: Automation) -> dict[str, Any]:
    return {"channel": "comment", "kind": "text", "text": _pick_comment_reply(automation)}


def _build_direct_payload(automation: Automation, assume_followed: bool = False) -> dict[str, Any]:
    """برای سازگاری با شبیه‌ساز و تست‌های قدیمی."""
    if automation.require_follow and not assume_followed:
        return {
            "channel": "direct",
            "kind": "follow_prompt",
            "prompt_text": automation.follow_prompt_text,
            "button_text": automation.follow_prompt_button,
        }
    items = automation.get_ordered_response_items()
    if items:
        first = items[0]
        if first.kind == Automation.DirectKind.TEXT:
            return {
                "channel": "direct",
                "kind": "text",
                "text": first.text,
                "buttons": build_boxapi_buttons(first.buttons),
            }
        url = first.media_upload.boxapi_url if first.media_upload else ""
        return {"channel": "direct", "kind": first.kind, "url": url}
    return {"channel": "direct", "kind": "text", "text": automation.direct_message_text}


def build_boxapi_buttons(raw_buttons: Any) -> list[dict[str, str]]:
    """
    دکمه‌های ذخیره‌شده در آیتم متنی را به فرمت رسمی BoxAPI تبدیل می‌کند:
    - لینک‌دار: {"type": "web_url", "title": "...", "url": "https://..."}
    - تعاملی بدون لینک: {"type": "postback", "title": "...", "payload": "BTN_TEXT:..."}
    """
    if not isinstance(raw_buttons, list):
        return []
    result: list[dict[str, str]] = []
    for btn in raw_buttons[:MAX_BUTTONS_PER_MESSAGE]:
        if not isinstance(btn, dict):
            continue
        title = str(btn.get("title") or "").strip()[:20]
        if not title:
            continue
        has_url = bool(btn.get("has_url")) or btn.get("type") == "web_url"
        url = str(btn.get("url") or "").strip()
        if has_url and url:
            result.append({"type": "web_url", "title": title, "url": url})
        else:
            result.append(
                {
                    "type": "postback",
                    "title": title,
                    "payload": f"{INTERACTIVE_BUTTON_PREFIX}{title}",
                }
            )
    return result


def _matches_keywords(automation: Automation, text: str) -> bool:
    """تطبیق متن ورودی (کامنت یا دایرکت) با کلیدواژه‌های قانون."""
    normalized_text = _normalize(text)
    if not normalized_text:
        return False

    if (
        automation.match_type == Automation.MatchType.ANY
        and automation.target_type in (Automation.TargetType.POST, Automation.TargetType.STORY)
    ):
        return True

    keywords = list(automation.keywords.values_list("value", flat=True))
    if not keywords:
        return False

    for raw_kw in keywords:
        kw = _normalize(raw_kw)
        if not kw:
            continue
        if automation.match_type == Automation.MatchType.EXACT:
            if normalized_text == kw:
                return True
        else:
            if kw in normalized_text:
                return True
    return False


def _matches_automation(
    automation: Automation,
    media_id: str,
    text: str,
) -> bool:
    """تطبیق قانون برای کامنت پست و ریلز."""
    if automation.target_type != Automation.TargetType.POST:
        return False
    if automation.post_media_id and str(automation.post_media_id) != str(media_id):
        return False
    return _matches_keywords(automation, text)


# ==================== ارسال پیام‌های تکی و چندگانه روی BoxAPI ====================


def _send_media_direct(*, account_id: str, recipient_id: str, kind: str, url: str) -> bool:
    """فایل مدیا (تصویر، صوت، ویدیو، PDF) را در دایرکت ارسال می‌کند."""
    if not url:
        return False
    if kind == Automation.DirectKind.IMAGE:
        return boxapi.send_image(
            account_id=account_id,
            recipient_id=recipient_id,
            images=[{"url": url}],
        )
    if kind in (
        Automation.DirectKind.AUDIO,
        Automation.DirectKind.VIDEO,
        Automation.DirectKind.FILE,
    ):
        return boxapi.send_attachment(
            account_id=account_id,
            recipient_id=recipient_id,
            attachment_type=kind,
            url=url,
        )
    return False


def _dispatch_dm_step(
    *,
    account_id: str,
    recipient_id: str,
    step: dict[str, Any],
) -> bool:
    """یک قدم واحد از توالی پیام دایرکت را به سرویس ارسال می‌فرستد."""
    kind = step.get("kind")
    if kind == Automation.DirectKind.TEXT:
        return boxapi.send_message(
            account_id=account_id,
            recipient_id=recipient_id,
            message=str(step.get("text") or ""),
            buttons=step.get("buttons") or None,
        )
    if kind == Automation.DirectKind.SHOWCASE:
        elements = step.get("elements") or []
        if not elements:
            return False
        return boxapi.send_generic_template(
            account_id=account_id,
            recipient_id=recipient_id,
            elements=elements,
        )
    return _send_media_direct(
        account_id=account_id,
        recipient_id=recipient_id,
        kind=str(kind or ""),
        url=str(step.get("url") or ""),
    )


def advance_dm_sequence(*, account_id: str, recipient_id: str) -> bool:
    """
    پس از دریافت تأییدیهٔ وبهوک اکشن قبلی، پیام بعدیِ صف دایرکت را ارسال می‌کند.
    بدین ترتیب ترتیب پیام‌ها در چت کاربر ۱۰۰٪ مطابق چیدمان کاربر حفظ می‌شود.
    """
    from product.direct.common.cache_store import pop_next_dm_sequence_step

    next_step = pop_next_dm_sequence_step(account_id, recipient_id)
    if not next_step:
        return False
    ok = _dispatch_dm_step(
        account_id=account_id,
        recipient_id=recipient_id,
        step=next_step,
    )
    logger.info(
        "Advanced ordered DM sequence | account_id=%s | recipient_id=%s | kind=%s | ok=%s",
        account_id,
        recipient_id,
        next_step.get("kind"),
        ok,
    )
    return ok


def send_response_items(
    *,
    account_id: str,
    recipient_id: str,
    items: list[AutomationResponseItem],
    async_chain: bool | None = None,
) -> tuple[bool, list[dict[str, Any]]]:
    """
    پیام‌های مرتب‌شده (۱ تا ۵ پیام) را با تضمین ترتیب ارسال می‌کند:
    - در حالت عملیاتی (async_chain=True): پیام اول بلافاصله ارسال می‌شود و پیام‌های بعدی
      در صف اشتراکی قرار می‌گیرند تا هر پیام دقیقاً پس از تأییدیهٔ وبهوک پیام قبلی ارسال شود.
    - در تست‌های واحد (یا اگر فقط ۱ قدم باشد): مستقیم و هم‌زمان ارسال می‌شود.
    """
    from product.direct.common.cache_store import (
        clear_dm_sequence_queue,
        set_dm_sequence_queue,
    )

    if not items:
        return False, []

    if async_chain is None:
        async_chain = "test" not in sys.argv

    steps: list[dict[str, Any]] = []
    sent_results: list[dict[str, Any]] = []

    for item in items:
        if item.kind == Automation.DirectKind.TEXT:
            text_val = (item.text or "").strip()
            if not text_val:
                continue
            buttons = build_boxapi_buttons(item.buttons)
            steps.append({"kind": Automation.DirectKind.TEXT, "text": text_val, "buttons": buttons or None})
            sent_results.append(
                {
                    "position": item.position,
                    "kind": "text",
                    "text": text_val[:120],
                    "buttons_count": len(buttons),
                    "ok": True,
                }
            )
        elif item.kind == Automation.DirectKind.FORM:
            from product.direct.tools.forms_services import start_form

            if not item.conversation_form:
                continue
            started = start_form(item.conversation_form, item.automation.connection, recipient_id)
            if not started:
                continue
            steps.append(
                {
                    "kind": Automation.DirectKind.TEXT,
                    "text": started.get("intro_text") or started["text"],
                    "buttons": started.get("buttons"),
                }
            )
            if started.get("first_question_text"):
                steps.append(
                    {
                        "kind": Automation.DirectKind.TEXT,
                        "text": started["first_question_text"],
                        "buttons": None,
                    }
                )
            sent_results.append(
                {
                    "position": item.position,
                    "kind": "form",
                    "form_id": item.conversation_form_id,
                    "form_name": item.conversation_form.name,
                    "submission_id": started["submission_id"],
                    "ok": True,
                }
            )
        elif item.kind == Automation.DirectKind.SHOWCASE:
            elements = item.showcase.to_boxapi_elements() if item.showcase else []
            if not elements:
                continue
            steps.append({"kind": Automation.DirectKind.SHOWCASE, "elements": elements})
            sent_results.append(
                {
                    "position": item.position,
                    "kind": "showcase",
                    "showcase_id": item.showcase_id,
                    "showcase_name": item.showcase.name if item.showcase else "",
                    "cards_count": len(elements),
                    "ok": True,
                }
            )
        else:
            url = item.media_upload.boxapi_url if item.media_upload else ""
            steps.append({"kind": item.kind, "url": url})
            sent_results.append(
                {
                    "position": item.position,
                    "kind": item.kind,
                    "url": url,
                    "ok": True,
                }
            )

    if not steps:
        return False, []

    # اعمال «دعوت نرم به فالو» و «(پیام خودکار 🤖)» روی آخرین پیام متنی (با تضمین سقف ۱۰۰۰ بایت)
    automation_obj = getattr(items[0], "automation", None) if items else None
    has_form_item = any(it.kind == Automation.DirectKind.FORM for it in items)
    invite_text, append_auto = _get_dm_safety_suffix(automation_obj)
    if (invite_text or append_auto) and not has_form_item:
        last_text_idx = None
        for idx, st in enumerate(steps):
            if st.get("kind") == Automation.DirectKind.TEXT:
                last_text_idx = idx
        if last_text_idx is not None:
            steps[last_text_idx]["text"] = compose_safe_dm_text(
                steps[last_text_idx]["text"],
                follow_invite_text=invite_text,
                append_auto_label=append_auto,
            )
        elif invite_text:
            steps.append(
                {
                    "kind": Automation.DirectKind.TEXT,
                    "text": compose_safe_dm_text(invite_text, append_auto_label=append_auto),
                    "buttons": None,
                }
            )

    # در حالت زنجیرهٔ وبهوک (سرور واقعی) و بیش از ۱ قدم:
    # ابتدا بقیه قدم‌ها را در صف می‌گذاریم، سپس قدم ۱ را می‌فرستیم تا به محض آمدن کال‌بک، قدم ۲ ارسال شود.
    if async_chain and len(steps) > 1:
        set_dm_sequence_queue(account_id, recipient_id, steps[1:])
        first_ok = _dispatch_dm_step(
            account_id=account_id,
            recipient_id=recipient_id,
            step=steps[0],
        )
        if not first_ok:
            # اگر قدم اول حتی در صف سرویس ثبت نشد، صف را پاک نکنیم یا قدم بعدی را جلو ببریم
            clear_dm_sequence_queue(account_id, recipient_id)
            if sent_results:
                sent_results[0]["ok"] = False
            return False, sent_results
        return True, sent_results

    # تک‌قدم یا محیط تست واحد: ارسال مستقیم به ترتیب
    any_success = False
    for idx, step in enumerate(steps):
        ok = _dispatch_dm_step(
            account_id=account_id,
            recipient_id=recipient_id,
            step=step,
        )
        if idx < len(sent_results):
            sent_results[idx]["ok"] = ok
        any_success = any_success or ok

    return any_success, sent_results


def send_single_comment_item_via_private_reply(
    *,
    account_id: str,
    comment_id: str,
    recipient_id: str,
    item: AutomationResponseItem,
) -> tuple[bool, dict[str, Any]]:
    """
    وقتی قانون کامنت فقط ۱ پیام دارد، بدون نیاز به پیام دریافت محتوا مستقیماً آن پیام را ارسال می‌کند.
    """
    if item.kind == Automation.DirectKind.TEXT:
        text_val = (item.text or "").strip()
        if not text_val:
            return False, {"kind": "text", "error": "empty_text"}
        invite_text, append_auto = _get_dm_safety_suffix(getattr(item, "automation", None))
        final_text = compose_safe_dm_text(
            text_val,
            follow_invite_text=invite_text,
            append_auto_label=append_auto,
        )
        buttons = build_boxapi_buttons(item.buttons)
        ok = boxapi.send_private_reply(
            account_id=account_id,
            comment_id=comment_id,
            message=final_text,
            buttons=buttons or None,
        )
        return ok, {"kind": "text", "text": final_text[:200], "buttons_count": len(buttons), "send_success": ok}

    if item.kind == Automation.DirectKind.FORM:
        from product.direct.tools.forms_services import start_form

        if not item.conversation_form:
            return False, {"kind": "form", "error": "missing_form"}
        started = start_form(item.conversation_form, item.automation.connection, recipient_id)
        if not started:
            return False, {"kind": "form", "error": "form_not_startable"}
        ok = boxapi.send_private_reply(
            account_id=account_id,
            comment_id=comment_id,
            message=started["text"],
            buttons=started.get("buttons"),
        )
        return ok, {
            "kind": "form",
            "form_id": item.conversation_form_id,
            "submission_id": started["submission_id"],
            "send_success": ok,
        }

    if item.kind == Automation.DirectKind.SHOWCASE:
        elements = item.showcase.to_boxapi_elements() if item.showcase else []
        if not elements:
            return False, {"kind": "showcase", "error": "empty_showcase"}
        placeholder_ok = boxapi.send_private_reply(
            account_id=account_id,
            comment_id=comment_id,
            message=MEDIA_PLACEHOLDER_TEXT,
        )
        if not placeholder_ok:
            return False, {"kind": "showcase", "showcase_id": item.showcase_id, "send_success": False}
        ok = boxapi.send_generic_template(
            account_id=account_id,
            recipient_id=recipient_id,
            elements=elements,
        )
        return ok, {"kind": "showcase", "showcase_id": item.showcase_id, "cards_count": len(elements), "send_success": ok}

    url = item.media_upload.boxapi_url if item.media_upload else ""
    if not url:
        return False, {"kind": item.kind, "error": "missing_media_url"}

    placeholder_ok = boxapi.send_private_reply(
        account_id=account_id,
        comment_id=comment_id,
        message=MEDIA_PLACEHOLDER_TEXT,
    )
    if not placeholder_ok:
        return False, {"kind": item.kind, "url": url, "send_success": False}

    ok = _send_media_direct(
        account_id=account_id,
        recipient_id=recipient_id,
        kind=item.kind,
        url=url,
    )
    return ok, {"kind": item.kind, "url": url, "send_success": ok}


def send_comment_content_gate(
    *,
    account_id: str,
    comment_id: str,
    rule: Automation,
    event: IncomingComment,
) -> tuple[bool, dict[str, Any]]:
    """
    برای پاسخ کامنت با بیش از ۱ پیام، پیام آغازگر + دکمه «دریافت محتوا» را با private_reply می‌فرستد.
    با کلیک کاربر روی دکمه، پنجره چت باز شده و تمام ۵ پیام به ترتیب ارسال می‌شوند.
    """
    prompt_text = (rule.opening_prompt_text or "").strip() or DEFAULT_OPENING_PROMPT_TEXT
    button_text = (rule.opening_prompt_button or "").strip() or DEFAULT_OPENING_BUTTON_TEXT
    button_payload = f"{CONTENT_GATE_PAYLOAD_PREFIX}{rule.pk}_{event.pk}"

    ok = boxapi.send_private_reply(
        account_id=account_id,
        comment_id=comment_id,
        message=prompt_text,
        buttons=[{"type": "postback", "title": button_text[:20], "payload": button_payload}],
    )
    return ok, {
        "channel": "direct",
        "kind": "content_gate",
        "stage": "content_gate_sent",
        "prompt_text": prompt_text,
        "button_text": button_text,
        "button_payload": button_payload,
        "send_success": ok,
    }


# ==================== شبیه‌ساز کامنت (سازگاری با تست‌های قدیمی) ====================


@transaction.atomic
def simulate_comment(*, connection, comment_id, media_id, text, assume_followed=False):
    """شبیه‌سازی اجرای قوانین کامنت برای تست‌های موتور."""
    connection = InstagramConnection.objects.select_for_update().get(pk=connection.pk)
    if connection.status not in (
        InstagramConnection.Status.SIMULATED,
        InstagramConnection.Status.CONNECTED,
    ):
        raise ValidationError("حساب انتخاب‌شده فعال نیست.")
    require_connection(connection, "smart_comments")

    event, created = IncomingComment.objects.get_or_create(
        connection=connection,
        external_comment_id=comment_id,
        defaults={"media_id": media_id, "text": text},
    )
    if not created:
        return event, list(event.executions.select_related("automation")), False

    rules = (
        Automation.objects.filter(connection=connection, is_active=True)
        .exclude(target_type=Automation.TargetType.DIRECT)
        .prefetch_related("keywords", "comment_replies", "response_items__media_upload")
    )
    executions = []
    for rule in rules:
        if not _matches_automation(rule, media_id, text):
            continue
        if rule.reply_channel == Automation.ReplyChannel.COMMENT:
            payload = _build_comment_payload(rule)
            status = AutomationExecution.Status.SIMULATED
        elif rule.reply_channel == Automation.ReplyChannel.BOTH:
            comment_payload = _build_comment_payload(rule)
            direct_payload = _build_direct_payload(rule, assume_followed=assume_followed)
            payload = {"channel": "both", "comment": comment_payload, "direct": direct_payload}
            status = (
                AutomationExecution.Status.FOLLOW_REQUIRED
                if direct_payload["kind"] == "follow_prompt"
                else AutomationExecution.Status.SIMULATED
            )
        else:
            payload = _build_direct_payload(rule, assume_followed=assume_followed)
            status = (
                AutomationExecution.Status.FOLLOW_REQUIRED
                if payload["kind"] == "follow_prompt"
                else AutomationExecution.Status.SIMULATED
            )
        executions.append(
            AutomationExecution.objects.create(
                automation=rule,
                event=event,
                status=status,
                response_payload=payload,
            )
        )
    return event, executions, True


# ==================== پردازش کامنت واقعی (BoxAPI Webhook) ====================


def process_real_comment(
    *,
    connection,
    comment_id,
    media_id,
    text,
    username="",
    customer_id="",
):
    """پردازش کامنت واقعی پست و ریلز از وبهوک BoxAPI با چک اشتراک و پشتیبانی از چندپیامه."""
    if not connection.instagram_user_id:
        return []

    try:
        require_connection(connection, "smart_reply")
    except ValidationError as exc:
        logger.info(
            "Skipping comment on @%s: subscription check failed (%s)",
            connection.username,
            exc.messages[0] if exc.messages else exc,
        )
        return []

    account_id = connection.instagram_user_id
    if (customer_id and str(customer_id) == str(account_id)) or (
        username and username.strip().lower() == (connection.username or "").strip().lower()
    ):
        return []

    rules = (
        Automation.objects.filter(
            connection=connection,
            is_active=True,
            target_type=Automation.TargetType.POST,
        )
        .prefetch_related("keywords", "comment_replies", "response_items__media_upload")
    )
    matched_rules = [r for r in rules if _matches_automation(r, media_id, text)]
    if not matched_rules:
        return []

    event, created = IncomingComment.objects.get_or_create(
        connection=connection,
        external_comment_id=comment_id,
        defaults={
            "media_id": media_id,
            "text": text,
            "customer_id": customer_id,
            "customer_username": username,
        },
    )
    if not created:
        return []

    created_executions: list[AutomationExecution] = []
    private_reply_used = False

    for rule in matched_rules:
        # ۱. پاسخ عمومی زیر کامنت (فقط کامنت یا هم‌زمان کامنت + دایرکت)
        comment_reply_meta = None
        if rule.reply_channel in (Automation.ReplyChannel.COMMENT, Automation.ReplyChannel.BOTH):
            reply_text = _pick_comment_reply(rule)
            if reply_text:
                ok_comment = boxapi.reply_to_comment(
                    account_id=account_id,
                    comment_id=comment_id,
                    message=reply_text,
                )
                comment_reply_meta = {"text": reply_text, "send_success": ok_comment}
            if rule.reply_channel == Automation.ReplyChannel.COMMENT:
                if comment_reply_meta:
                    created_executions.append(
                        AutomationExecution.objects.create(
                            automation=rule,
                            event=event,
                            status=AutomationExecution.Status.SENT if comment_reply_meta["send_success"] else AutomationExecution.Status.FAILED,
                            response_payload={"channel": "comment", "kind": "text", **comment_reply_meta},
                        )
                    )
                continue

        exec_channel = "both" if rule.reply_channel == Automation.ReplyChannel.BOTH else "direct"
        extra_meta = {"comment_reply": comment_reply_meta} if comment_reply_meta else {}

        # ۲. پاسخ در دایرکت (محدودیت متا: حداکثر یک private_reply به ازای هر کامنت)
        if private_reply_used:
            logger.info("Skipping extra direct rule '%s' on comment_id=%s (private_reply already used)", rule.name, comment_id)
            if comment_reply_meta:
                created_executions.append(
                    AutomationExecution.objects.create(
                        automation=rule,
                        event=event,
                        status=AutomationExecution.Status.SENT if comment_reply_meta["send_success"] else AutomationExecution.Status.FAILED,
                        response_payload={"channel": "both", "kind": "comment_only", **extra_meta},
                    )
                )
            continue

        # ۲-الف. اگر فالو اجباری روشن است
        if rule.require_follow:
            if not customer_id:
                AutomationExecution.objects.create(
                    automation=rule,
                    event=event,
                    status=AutomationExecution.Status.FAILED,
                    response_payload={"channel": exec_channel, "kind": "follow_check", "error": "no_customer_id", **extra_meta},
                )
                continue

            req_ok = boxapi.get_follow_status(account_id=account_id, customer_id=customer_id)
            created_executions.append(
                AutomationExecution.objects.create(
                    automation=rule,
                    event=event,
                    status=AutomationExecution.Status.FOLLOW_REQUIRED if req_ok else AutomationExecution.Status.FAILED,
                    response_payload={
                        "channel": exec_channel,
                        "kind": "follow_check",
                        "stage": "pending_initial" if req_ok else "failed",
                        "customer_id": customer_id,
                        "account_id": account_id,
                        **extra_meta,
                    },
                )
            )
            if req_ok:
                private_reply_used = True
            continue

        # ۲-ب. بدون فالو اجباری: ۱ پیام مستقیم ارسال می‌شود؛ ۲ تا ۵ پیام ابتدا پیام آغازگر «دریافت محتوا» می‌فرستد
        items = rule.get_ordered_response_items()
        if not items:
            if comment_reply_meta:
                created_executions.append(
                    AutomationExecution.objects.create(
                        automation=rule,
                        event=event,
                        status=AutomationExecution.Status.SENT if comment_reply_meta["send_success"] else AutomationExecution.Status.FAILED,
                        response_payload={"channel": "both", "kind": "comment_only", **extra_meta},
                    )
                )
            continue

        if len(items) == 1:
            ok, payload = send_single_comment_item_via_private_reply(
                account_id=account_id,
                comment_id=comment_id,
                recipient_id=customer_id,
                item=items[0],
            )
            created_executions.append(
                AutomationExecution.objects.create(
                    automation=rule,
                    event=event,
                    status=AutomationExecution.Status.SENT if ok else AutomationExecution.Status.FAILED,
                    response_payload={"channel": exec_channel, **payload, **extra_meta},
                )
            )
        else:
            ok, payload = send_comment_content_gate(
                account_id=account_id,
                comment_id=comment_id,
                rule=rule,
                event=event,
            )
            payload.update({"channel": exec_channel, "customer_id": customer_id, "account_id": account_id, "items_count": len(items), **extra_meta})
            created_executions.append(
                AutomationExecution.objects.create(
                    automation=rule,
                    event=event,
                    status=AutomationExecution.Status.FOLLOW_REQUIRED if ok else AutomationExecution.Status.FAILED,
                    response_payload=payload,
                )
            )

        private_reply_used = True

    return created_executions


# ==================== پردازش ریپلای استوری واقعی (کاملاً مجزا از دایرکت) ====================


def process_real_story_reply(
    *,
    connection: InstagramConnection,
    sender_id: str,
    message_id: str,
    text: str,
    story_id: str = "",
    story_url: str = "",
) -> bool:
    """
    ریپلای کاربر روی استوری را فقط با قوانین target_type=STORY تطبیق می‌دهد
    (اگر قانونی پیدا نشد هرگز سراغ قوانین دایرکت عادی نمی‌رود).
    چون ریپلای استوری پنجره ۲۴ ساعته چت را باز می‌کند، هر ۱ تا ۵ پیام مستقیماً ارسال می‌شوند.
    """
    if not connection.instagram_user_id or not sender_id or not text or not text.strip():
        return False

    try:
        require_connection(connection, "smart_reply")
    except ValidationError as exc:
        logger.info(
            "Skipping story reply on @%s: subscription check failed (%s)",
            connection.username,
            exc.messages[0] if exc.messages else exc,
        )
        return False

    ext_mid = str(message_id or "").strip()
    if ext_mid and IncomingDirectMessage.objects.filter(
        connection=connection, external_message_id=ext_mid
    ).exists():
        logger.debug("Skipping duplicate story reply message_id=%s", ext_mid)
        return False

    story_rules = list(
        Automation.objects.filter(
            connection=connection,
            is_active=True,
            target_type=Automation.TargetType.STORY,
        )
        .prefetch_related("keywords", "response_items__media_upload")
        .order_by("pk")
    )
    # اولویت با قانون اختصاصی همان استوری، سپس قوانین «همه استوری‌ها»
    story_rules.sort(key=lambda r: (0 if (story_id and str(r.post_media_id) == str(story_id)) else 1, r.pk))

    matched_rule = None
    for rule in story_rules:
        if rule.post_media_id and str(rule.post_media_id) != str(story_id):
            continue
        if _matches_keywords(rule, text):
            matched_rule = rule
            break

    if not matched_rule:
        return False

    items = matched_rule.get_ordered_response_items()
    if not items:
        return False

    ok, sent_results = send_response_items(
        account_id=connection.instagram_user_id,
        recipient_id=sender_id,
        items=items,
    )

    if ext_mid:
        IncomingDirectMessage.objects.get_or_create(
            connection=connection,
            external_message_id=ext_mid,
            defaults={
                "sender_id": str(sender_id)[:100],
                "text": text[:2000],
                "response": {
                    "trigger": "story_reply",
                    "story_id": story_id,
                    "story_url": story_url[:500],
                    "automation_id": matched_rule.pk,
                    "automation_name": matched_rule.name,
                    "ok": ok,
                    "items": sent_results,
                },
            },
        )
    return ok


# ==================== پردازش دایرکت واقعی (BoxAPI Webhook & دکمه تعاملی) ====================


def process_real_direct_message(
    *,
    connection: InstagramConnection,
    sender_id: str,
    message_id: str,
    text: str,
) -> bool:
    """
    پیام دایرکت ورودی (یا کلیک دکمه تعاملی بدون لینک) را با قوانین پاسخ هوشمند (target_type=DIRECT)
    تطبیق می‌دهد و تمام ۱ تا ۵ پیام مرتب‌شده را به ترتیب ارسال می‌کند.
    """
    if not connection.instagram_user_id or not sender_id or not text or not text.strip():
        return False

    try:
        require_connection(connection, "smart_reply")
    except ValidationError as exc:
        logger.info(
            "Skipping DM on @%s: subscription check failed (%s)",
            connection.username,
            exc.messages[0] if exc.messages else exc,
        )
        return False

    ext_mid = str(message_id or "").strip()
    if ext_mid and IncomingDirectMessage.objects.filter(
        connection=connection, external_message_id=ext_mid
    ).exists():
        logger.debug("Skipping duplicate DM message_id=%s", ext_mid)
        return False

    direct_rules = (
        Automation.objects.filter(
            connection=connection,
            is_active=True,
            target_type=Automation.TargetType.DIRECT,
        )
        .prefetch_related("keywords", "response_items__media_upload")
        .order_by("pk")
    )

    matched_rule = None
    for rule in direct_rules:
        if _matches_keywords(rule, text):
            matched_rule = rule
            break

    if not matched_rule:
        return False

    items = matched_rule.get_ordered_response_items()
    if not items:
        return False

    ok, sent_results = send_response_items(
        account_id=connection.instagram_user_id,
        recipient_id=sender_id,
        items=items,
    )

    if ext_mid:
        IncomingDirectMessage.objects.get_or_create(
            connection=connection,
            external_message_id=ext_mid,
            defaults={
                "sender_id": str(sender_id)[:100],
                "text": text[:2000],
                "response": {
                    "automation_id": matched_rule.pk,
                    "automation_name": matched_rule.name,
                    "ok": ok,
                    "items": sent_results,
                },
            },
        )
    return ok
