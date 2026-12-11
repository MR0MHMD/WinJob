"""ویوهای پنل پاسخ هوشمند وین دایرکت (کامنت پست، لایو و دایرکت با تا ۵ پیام مرتب‌شده)."""

from __future__ import annotations

import json
import jdatetime
import logging
import os
from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.core.validators import URLValidator
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.http import JsonResponse
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from product.direct.automations.forms import AutomationForm, SimulationForm
from product.direct.automations.models import (
    Automation,
    AutomationExecution,
    AutomationKeyword,
    AutomationResponseItem,
    IncomingComment,
    CommentReplyTemplate,
    IncomingDirectMessage,
    MediaUpload,
)
from product.direct.automations.services import simulate_comment
from product.direct.common.context import owner_context
from product.direct.common.boxapi import delete_file, upload_file
from product.direct.connections.models import InstagramConnection
from product.direct.tools.models import ConversationForm
from product.direct.tools.models import Showcase
from product.direct.common.safety import contains_url, utf8_byte_length
from product.direct.constants import (
    AUTO_MESSAGE_DISCLOSURE_LABEL,
    BOXAPI_MAX_IMAGE_MB,
    BOXAPI_MAX_MEDIA_MB,
    DEFAULT_FOLLOW_INVITE_TEXT,
    DEFAULT_OPENING_BUTTON_TEXT,
    DEFAULT_OPENING_PROMPT_TEXT,
    MAX_BUTTONS_PER_MESSAGE,
    META_DM_MAX_UTF8_BYTES,
    MIN_COMMENT_REPLIES,
    MAX_COMMENT_REPLIES,
    MAX_KEYWORDS,
    MAX_RESPONSE_ITEMS,
)
from product.direct.subscriptions.access import require_connection, require_feature
from product.direct.subscriptions.services import as_datetime

logger = logging.getLogger(__name__)

_URL_VALIDATOR = URLValidator(schemes=["http", "https"])

_MEDIA_ALLOWED_EXTS = {
    "image": [".png", ".jpg", ".jpeg"],
    "audio": [".aac", ".m4a", ".wav", ".mp4"],
    "video": [".mp4", ".ogg", ".avi", ".mov", ".webm"],
    "file": [".pdf"],
}

_MEDIA_MAX_BYTES = {
    "image": BOXAPI_MAX_IMAGE_MB * 1024 * 1024,
    "audio": BOXAPI_MAX_MEDIA_MB * 1024 * 1024,
    "video": BOXAPI_MAX_MEDIA_MB * 1024 * 1024,
    "file": BOXAPI_MAX_MEDIA_MB * 1024 * 1024,
}

_MIME_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/m4a",
    ".wav": "audio/wav",
    ".aac": "audio/aac",
    ".mov": "video/quicktime",
    ".avi": "video/x-msvideo",
    ".webm": "video/webm",
    ".ogg": "video/ogg",
    ".pdf": "application/pdf",
}


# ==================== Helpers ====================


def _extract_keywords(request) -> list[str]:
    raw = request.POST.getlist("keywords[]")
    keywords: list[str] = []
    seen: set[str] = set()
    for value in raw:
        value = (value or "").strip()
        if not value:
            continue
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        keywords.append(value)
        if len(keywords) >= MAX_KEYWORDS:
            break
    return keywords


def _extract_comment_replies(request) -> list[str]:
    raw = request.POST.getlist("comment_replies[]")
    replies: list[str] = []
    for value in raw:
        value = (value or "").strip()
        if not value:
            continue
        replies.append(value)
        if len(replies) >= MAX_COMMENT_REPLIES:
            break
    return replies


def _parse_response_items(request) -> list[dict]:
    """آرایه JSON پیام‌های مرتب‌شده (تا ۵ پیام) را از POST پارس و پاک‌سازی می‌کند."""
    raw_json = (request.POST.get("response_items_json") or "").strip()
    if not raw_json:
        return []
    try:
        parsed = json.loads(raw_json)
    except ValueError:
        raise ValidationError("ساختار پیام‌های پاسخ نامعتبر است.")

    if not isinstance(parsed, list):
        raise ValidationError("ساختار پیام‌های پاسخ نامعتبر است.")
    if len(parsed) > MAX_RESPONSE_ITEMS:
        raise ValidationError(f"حداکثر {MAX_RESPONSE_ITEMS} پیام در هر پاسخ هوشمند مجاز است.")

    has_form_item = any(isinstance(x, dict) and str(x.get("kind") or "").strip() == Automation.DirectKind.FORM for x in parsed)
    if has_form_item and len(parsed) > 1:
        raise ValidationError(
            "در پاسخ هوشمندِ دارای «فرم هوشمند»، به دلیل مکالمه‌ای بودن فرم، امکان افزودن پیام دیگری وجود ندارد."
        )

    valid_kinds = {c[0] for c in Automation.DirectKind.choices}
    cleaned: list[dict] = []

    for idx, raw_item in enumerate(parsed, start=1):
        if not isinstance(raw_item, dict):
            continue
        kind = str(raw_item.get("kind") or "text").strip()
        if kind not in valid_kinds:
            raise ValidationError(f"نوع پیام شماره {idx} نامعتبر است.")

        if kind == Automation.DirectKind.TEXT:
            text_val = str(raw_item.get("text") or "").strip()
            if not text_val:
                raise ValidationError(f"متن پیام شماره {idx} نمی‌تواند خالی باشد.")
            byte_len = utf8_byte_length(text_val)
            if byte_len > META_DM_MAX_UTF8_BYTES:
                raise ValidationError(
                    f"حجم متن پیام شماره {idx} ({byte_len} بایت) از سقف رسمی متا ({META_DM_MAX_UTF8_BYTES} بایت ≈ ۴۵۰ حرف فارسی) بیشتر است؛ لطفاً متن را کوتاه‌تر کنید."
                )

            raw_buttons = raw_item.get("buttons") or []
            if not isinstance(raw_buttons, list):
                raw_buttons = []
            cleaned_buttons = []
            for b_idx, btn in enumerate(raw_buttons[:MAX_BUTTONS_PER_MESSAGE], start=1):
                if not isinstance(btn, dict):
                    continue
                title = str(btn.get("title") or "").strip()
                if not title:
                    raise ValidationError(f"عنوان دکمه شماره {b_idx} در پیام {idx} خالی است.")
                has_url = bool(btn.get("has_url"))
                url = str(btn.get("url") or "").strip()
                if has_url:
                    if not url:
                        raise ValidationError(f"لینک دکمه «{title}» در پیام {idx} را وارد کنید.")
                    try:
                        _URL_VALIDATOR(url)
                    except ValidationError:
                        raise ValidationError(
                            f"نشانی لینک دکمه «{title}» باید با http:// یا https:// شروع شود."
                        )
                cleaned_buttons.append(
                    {
                        "title": title[:20],
                        "has_url": has_url,
                        "url": url if has_url else "",
                    }
                )

            cleaned.append(
                {
                    "position": idx,
                    "kind": kind,
                    "text": text_val,
                    "buttons": cleaned_buttons,
                    "media_upload_id": None,
                }
            )
        elif kind == Automation.DirectKind.FORM:
            form_id = raw_item.get("form_id")
            if not form_id or not str(form_id).isdigit():
                raise ValidationError(f"فرم هوشمند مربوط به پیام شماره {idx} انتخاب نشده است.")
            form_obj = (
                ConversationForm.objects.filter(pk=int(form_id), connection__owner=request.user)
                .prefetch_related("questions")
                .first()
            )
            if not form_obj:
                raise ValidationError(f"فرم انتخاب‌شده در پیام شماره {idx} یافت نشد.")
            if not form_obj.questions.exists():
                raise ValidationError(f"فرم «{form_obj.name}» هیچ سؤالی ندارد.")
            cleaned.append(
                {
                    "position": idx,
                    "kind": kind,
                    "text": "",
                    "buttons": [],
                    "media_upload_id": None,
                    "showcase_id": None,
                    "form_id": form_obj.pk,
                    "conversation_form": form_obj,
                }
            )
        elif kind == Automation.DirectKind.SHOWCASE:
            showcase_id = raw_item.get("showcase_id")
            if not showcase_id or not str(showcase_id).isdigit():
                raise ValidationError(f"ویترین مربوط به پیام شماره {idx} انتخاب نشده است.")
            showcase_obj = (
                Showcase.objects.filter(pk=int(showcase_id), connection__owner=request.user)
                .prefetch_related("cards")
                .first()
            )
            if not showcase_obj:
                raise ValidationError(f"ویترین پیام شماره {idx} یافت نشد یا متعلق به شما نیست.")
            if not showcase_obj.cards.exists():
                raise ValidationError(f"ویترین «{showcase_obj.name}» هیچ کارتی ندارد.")
            cleaned.append(
                {
                    "position": idx,
                    "kind": kind,
                    "text": "",
                    "buttons": [],
                    "media_upload_id": None,
                    "showcase_id": showcase_obj.pk,
                    "showcase": showcase_obj,
                }
            )
        else:
            media_id = raw_item.get("media_upload_id")
            if not media_id or not str(media_id).isdigit():
                raise ValidationError(f"فایل مربوط به پیام شماره {idx} آپلود نشده است.")
            media_obj = MediaUpload.objects.filter(pk=int(media_id)).first()
            if not media_obj:
                raise ValidationError(f"فایل پیام شماره {idx} یافت نشد؛ لطفاً دوباره آپلود کنید.")
            if media_obj.file_kind != kind:
                raise ValidationError(f"نوع فایل آپلودشده با نوع پیام شماره {idx} همخوانی ندارد.")
            cleaned.append(
                {
                    "position": idx,
                    "kind": kind,
                    "text": "",
                    "buttons": [],
                    "media_upload_id": media_obj.pk,
                    "media_upload": media_obj,
                }
            )

    return cleaned


def _serialize_response_items(automation: Automation) -> list[dict]:
    """آیتم‌های ذخیره شده را برای نمایش و ویرایش در استودیو به JSON تبدیل می‌کند."""
    items = automation.get_ordered_response_items()
    serialized = []
    for idx, item in enumerate(items, start=1):
        media = item.media_upload
        sc = item.showcase
        cf = item.conversation_form
        serialized.append(
            {
                "position": idx,
                "kind": item.kind,
                "text": item.text or "",
                "buttons": item.buttons or [],
                "showcase_id": sc.pk if sc else None,
                "showcase_name": sc.name if sc else "",
                "form_id": cf.pk if cf else None,
                "form_name": cf.name if cf else "",
                "media_upload_id": media.pk if media else None,
                "media": (
                    {
                        "id": media.pk,
                        "url": media.boxapi_url,
                        "file_id": media.boxapi_file_id,
                        "name": media.file_name,
                        "size": media.file_size,
                        "size_display": media.get_size_display(),
                        "kind": media.file_kind,
                    }
                    if media
                    else None
                ),
            }
        )
    return serialized


def _save_keywords(automation: Automation, keywords: list[str]) -> None:
    automation.keywords.all().delete()
    AutomationKeyword.objects.bulk_create(
        [AutomationKeyword(automation=automation, value=v) for v in keywords]
    )


def _save_comment_replies(automation: Automation, replies: list[str], reply_channel: str) -> None:
    automation.comment_replies.all().delete()
    if reply_channel not in (Automation.ReplyChannel.COMMENT, Automation.ReplyChannel.BOTH):
        return
    CommentReplyTemplate.objects.bulk_create(
        [CommentReplyTemplate(automation=automation, text=t) for t in replies]
    )


def _save_response_items(automation: Automation, cleaned_items: list[dict], reply_channel: str) -> None:
    """پیام‌های مرتب‌شده را ذخیره و فیلدهای سازگاری روی خود Automation را همگام می‌کند."""
    automation.response_items.all().delete()
    if reply_channel not in (Automation.ReplyChannel.DIRECT, Automation.ReplyChannel.BOTH):
        return

    created_objs = []
    for idx, item in enumerate(cleaned_items, start=1):
        media_obj = item.get("media_upload")
        if media_obj:
            media_obj.mark_attached()
        created_objs.append(
            AutomationResponseItem(
                automation=automation,
                position=idx,
                kind=item["kind"],
                text=item["text"],
                buttons=item["buttons"],
                media_upload=media_obj,
                showcase=item.get("showcase"),
                conversation_form=item.get("conversation_form"),
            )
        )
    AutomationResponseItem.objects.bulk_create(created_objs)

    # همگام‌سازی فیلدهای خلاصه با پیام اول برای سازگاری بخش‌های قدیمی
    if cleaned_items:
        first = cleaned_items[0]
        automation.direct_message_kind = first["kind"]
        automation.direct_message_text = first["text"] if first["kind"] == Automation.DirectKind.TEXT else ""
        automation.save(update_fields=["direct_message_kind", "direct_message_text", "updated_at"])


# ==================== استودیوی ساخت و ویرایش پاسخ هوشمند ====================


def _rule_form(request, *, instance=None):
    try:
        require_feature(request.user, "smart_reply")
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("direct:plans")

    owner_connections = list(
        InstagramConnection.objects.filter(
            owner=request.user,
            status=InstagramConnection.Status.CONNECTED,
        )
        .annotate(rule_count=Count("automations", distinct=True))
        .order_by("-created_at")
    )

    if not owner_connections:
        messages.warning(
            request, "برای ساخت پاسخ هوشمند، ابتدا یک پیج اینستاگرام را به‌صورت رسمی متصل کنید."
        )
        return redirect("direct:connections")

    single_connection = owner_connections[0] if len(owner_connections) == 1 else None
    initial_data = {}
    if not instance:
        initial_data = {
            "reply_channel": Automation.ReplyChannel.DIRECT,
            "target_type": Automation.TargetType.POST,
            "match_type": Automation.MatchType.CONTAINS,
            "direct_message_kind": Automation.DirectKind.TEXT,
            "opening_prompt_text": DEFAULT_OPENING_PROMPT_TEXT,
            "opening_prompt_button": DEFAULT_OPENING_BUTTON_TEXT,
            "follow_mode": Automation.FollowMode.NONE,
            "follow_invite_text": DEFAULT_FOLLOW_INVITE_TEXT,
            "append_auto_label": True,
        }
        if single_connection is not None:
            initial_data["connection"] = single_connection.pk

    form = AutomationForm(
        request.POST or None,
        request.FILES or None,
        instance=instance,
        owner=request.user,
        initial=initial_data,
    )

    posted_items_for_ui = None

    if request.method == "POST":
        keywords = _extract_keywords(request)
        replies = _extract_comment_replies(request)
        try:
            posted_items_raw = json.loads(request.POST.get("response_items_json") or "[]")
            if isinstance(posted_items_raw, list):
                posted_items_for_ui = posted_items_raw
        except ValueError:
            posted_items_for_ui = []

        if form.is_valid():
            target_type = form.cleaned_data["target_type"]
            reply_channel = (
                Automation.ReplyChannel.DIRECT
                if target_type in (
                    Automation.TargetType.DIRECT,
                    Automation.TargetType.STORY,
                )
                else form.cleaned_data["reply_channel"]
            )
            match_type = form.cleaned_data.get("match_type")
            try:
                if match_type == Automation.MatchType.ANY and target_type == Automation.TargetType.DIRECT:
                    raise ValidationError("حالت پاسخ به هر متنی فقط برای کامنت پست و ریپلای استوری مجاز است.")
                if match_type != Automation.MatchType.ANY and not keywords:
                    raise ValidationError("حداقل یک کلمهٔ فعال‌ساز وارد کنید.")
                if reply_channel in (Automation.ReplyChannel.COMMENT, Automation.ReplyChannel.BOTH):
                    if len(replies) < MIN_COMMENT_REPLIES:
                        raise ValidationError(
                            f"برای جلوگیری از تشخیص اسپم توسط اینستاگرام، حداقل {MIN_COMMENT_REPLIES} پاسخ متفاوت برای کامنت وارد کنید (حداکثر {MAX_COMMENT_REPLIES} پاسخ)."
                        )
                    _norm_map = str.maketrans({"ي": "ی", "ك": "ک", "ة": "ه"})
                    _norm_replies = [" ".join(r.translate(_norm_map).strip().split()).casefold() for r in replies]
                    if len(set(_norm_replies)) < len(_norm_replies):
                        raise ValidationError(
                            "متن‌های پاسخ کامنت نباید تکراری باشند؛ برای جلوگیری از اسپم، همه متن‌ها باید با یکدیگر متفاوت باشند."
                        )
                    for r_idx, r_text in enumerate(replies, start=1):
                        if contains_url(r_text):
                            raise ValidationError(
                                f"در پاسخ عمومی کامنت شماره {r_idx} لینک تشخیص داده شد. طبق قوانین ضداسپم متا، گذاشتن لینک در پاسخ عمومی زیر کامنت مجاز نیست و لینک‌ها را فقط در پیام دایرکت قرار دهید."
                            )

                cleaned_items = []
                if reply_channel in (Automation.ReplyChannel.DIRECT, Automation.ReplyChannel.BOTH):
                    cleaned_items = _parse_response_items(request)
                    if not cleaned_items:
                        raise ValidationError("حداقل یک پیام برای ارسال در دایرکت اضافه کنید.")

                opening_txt = (form.cleaned_data.get("opening_prompt_text") or "").strip()
                if opening_txt and utf8_byte_length(opening_txt) > META_DM_MAX_UTF8_BYTES:
                    raise ValidationError(
                        f"متن پیام آغازگر ({utf8_byte_length(opening_txt)} بایت) از سقف رسمی متا ({META_DM_MAX_UTF8_BYTES} بایت) بیشتر است."
                    )
                follow_txt = (form.cleaned_data.get("follow_prompt_text") or "").strip()
                if follow_txt and utf8_byte_length(follow_txt) > META_DM_MAX_UTF8_BYTES:
                    raise ValidationError(
                        f"متن پیام فالو ({utf8_byte_length(follow_txt)} بایت) از سقف رسمی متا ({META_DM_MAX_UTF8_BYTES} بایت) بیشتر است."
                    )

                require_connection(form.cleaned_data["connection"], "smart_reply")
            except ValidationError as error:
                form.add_error(None, error)
            else:
                with transaction.atomic():
                    automation = form.save(commit=False)
                    automation.post_is_simulated = False
                    if automation.follow_mode == Automation.FollowMode.REQUIRED:
                        automation.require_follow = True
                    else:
                        automation.require_follow = False

                    if target_type in (Automation.TargetType.DIRECT, Automation.TargetType.STORY):
                        automation.reply_channel = Automation.ReplyChannel.DIRECT
                        automation.require_follow = False
                        if automation.follow_mode == Automation.FollowMode.REQUIRED:
                            automation.follow_mode = Automation.FollowMode.NONE
                        automation.opening_prompt_text = ""
                        automation.opening_prompt_button = ""
                        if target_type == Automation.TargetType.DIRECT:
                            automation.post_media_id = ""
                    if automation.reply_channel == Automation.ReplyChannel.COMMENT:
                        automation.require_follow = False
                        automation.follow_mode = Automation.FollowMode.NONE

                    if not automation.pk:
                        automation.is_active = True
                    else:
                        automation.is_active = instance.is_active if instance else True
                    automation.save()

                    _save_keywords(automation, [] if automation.match_type == Automation.MatchType.ANY else keywords)
                    _save_comment_replies(automation, replies, automation.reply_channel)
                    _save_response_items(automation, cleaned_items, automation.reply_channel)

                messages.success(request, "پاسخ هوشمند با موفقیت ذخیره شد.")
                return redirect("direct:rules")

    editing = instance is not None
    existing_keywords = (
        _extract_keywords(request)
        if request.method == "POST"
        else (list(instance.keywords.values_list("value", flat=True)) if editing else [])
    )
    existing_replies = (
        _extract_comment_replies(request)
        if request.method == "POST"
        else (list(instance.comment_replies.values_list("text", flat=True)) if editing else [])
    )
    existing_response_items = (
        posted_items_for_ui
        if (request.method == "POST" and posted_items_for_ui is not None)
        else (_serialize_response_items(instance) if editing else [])
    )

    context = owner_context(request)
    context.update(
        {
            "form": form,
            "editing": editing,
            "instance": instance,
            "existing_keywords": json.dumps(existing_keywords, ensure_ascii=False),
            "existing_replies": json.dumps(existing_replies, ensure_ascii=False),
            "existing_response_items": json.dumps(existing_response_items, ensure_ascii=False),
            "forms_json": json.dumps(
                [
                    {
                        "id": cf.pk,
                        "name": cf.name,
                        "connection_id": cf.connection_id,
                        "cancel_keyword": cf.cancel_keyword or "لغو",
                        "completion_text": cf.completion_text or "",
                        "questions_count": len(list(cf.questions.all())),
                        "questions": [
                            {"prompt": q.prompt, "kind": q.kind, "options": q.options or ""}
                            for q in cf.questions.all().order_by("position", "pk")
                        ],
                    }
                    for cf in ConversationForm.objects.filter(
                        connection__owner=request.user,
                        is_active=True,
                    ).prefetch_related("questions").order_by("-created_at")
                ],
                ensure_ascii=False,
            ),
            "showcases_json": json.dumps(
                [
                    {
                        "id": sc.pk,
                        "name": sc.name,
                        "connection_id": sc.connection_id,
                        "cards_count": len(list(sc.cards.all())),
                        "cards": [
                            {
                                "title": card.title,
                                "subtitle": card.subtitle or "",
                                "image_url": card.get_image_url(),
                                "buttons": card.get_normalized_buttons(),
                            }
                            for card in sc.cards.all().order_by("position", "pk")
                        ],
                    }
                    for sc in Showcase.objects.filter(
                        connection__owner=request.user,
                        is_active=True,
                    ).prefetch_related("cards__media_upload").order_by("-created_at")
                ],
                ensure_ascii=False,
            ),
            "max_keywords": MAX_KEYWORDS,
            "min_replies": MIN_COMMENT_REPLIES,
            "max_replies": MAX_COMMENT_REPLIES,
            "max_response_items": MAX_RESPONSE_ITEMS,
            "max_buttons": MAX_BUTTONS_PER_MESSAGE,
            "meta_max_bytes": META_DM_MAX_UTF8_BYTES,
            "default_follow_invite_text": DEFAULT_FOLLOW_INVITE_TEXT,
            "auto_disclosure_label": AUTO_MESSAGE_DISCLOSURE_LABEL,
            "existing_active_keywords_json": json.dumps(
                {
                    str(conn.pk): list(
                        AutomationKeyword.objects.filter(
                            automation__connection=conn,
                            automation__is_active=True,
                        )
                        .exclude(automation_id=instance.pk if instance else None)
                        .values_list("value", flat=True)
                    )
                    for conn in owner_connections
                },
                ensure_ascii=False,
            ),
            "connected_pages": owner_connections,
            "single_connection": single_connection,
            "selected_connection_id": (
                str(form["connection"].value() or "")
                or (str(single_connection.pk) if single_connection else "")
            ),
            "connections_meta_json": json.dumps(
                {
                    str(c.pk): {
                        "username": c.username,
                        "avatar_url": c.profile_picture.url if c.profile_picture else "",
                        "rule_count": getattr(c, "rule_count", 0),
                    }
                    for c in owner_connections
                },
                ensure_ascii=False,
            ),
        }
    )
    return render(request, "product/direct/automations/editor.html", context)


# ==================== لیست قوانین پاسخ هوشمند ====================


@login_required()
def rules(request):
    """قوانین پاسخ هوشمند (کامنت پست، لایو و پیام دایرکت) را با فیلتر و سوییچ کارتی/جدولی نمایش می‌دهد."""
    base_queryset = Automation.objects.filter(connection__owner=request.user)

    stats = base_queryset.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        comment_triggers=Count(
            "id",
            filter=Q(target_type=Automation.TargetType.POST),
        ),
        story_triggers=Count("id", filter=Q(target_type=Automation.TargetType.STORY)),
        direct_triggers=Count("id", filter=Q(target_type=Automation.TargetType.DIRECT)),
        comment=Count("id", filter=Q(reply_channel=Automation.ReplyChannel.COMMENT)),
        direct=Count("id", filter=Q(reply_channel=Automation.ReplyChannel.DIRECT)),
    )

    queryset = (
        base_queryset.select_related("connection")
        .prefetch_related("keywords", "comment_replies", "response_items")
        .annotate(
            execution_count=Count("executions", distinct=True),
            items_count=Count("response_items", distinct=True),
        )
        .order_by("-created_at", "-pk")
    )

    q = request.GET.get("q", "").strip()
    if q:
        queryset = queryset.filter(
            Q(name__icontains=q)
            | Q(connection__username__icontains=q)
            | Q(keywords__value__icontains=q)
        ).distinct()

    target = request.GET.get("target", "")
    if target in (
        Automation.TargetType.POST,
        Automation.TargetType.STORY,
        Automation.TargetType.DIRECT,
    ):
        queryset = queryset.filter(target_type=target)
    else:
        target = ""

    channel = request.GET.get("channel", "")
    if channel in (
        Automation.ReplyChannel.COMMENT,
        Automation.ReplyChannel.DIRECT,
        Automation.ReplyChannel.BOTH,
    ):
        queryset = queryset.filter(reply_channel=channel)
    else:
        channel = ""

    connection_id = request.GET.get("connection", "")
    if connection_id.isdecimal():
        queryset = queryset.filter(connection_id=connection_id)
    else:
        connection_id = ""

    status = request.GET.get("status", "")
    if status == "active":
        queryset = queryset.filter(is_active=True)
    elif status == "inactive":
        queryset = queryset.filter(is_active=False)
    else:
        status = ""

    connections = InstagramConnection.objects.filter(owner=request.user).exclude(
        status=InstagramConnection.Status.SIMULATED
    )
    view_mode = request.GET.get("view", "grid").strip()
    if view_mode not in ("grid", "table"):
        view_mode = "grid"

    query_params = request.GET.copy()
    query_params.pop("page", None)
    querystring = query_params.urlencode()

    active_filters = []
    if q:
        active_filters.append({"key": "q", "label": f'جستجو: "{q}"', "icon": "search"})
    if target:
        labels = {"post": "پست و ریلز", "story": "ریپلای استوری", "direct": "پیام دایرکت"}
        icons = {"post": "image", "story": "play-circle", "direct": "chat-dots"}
        active_filters.append({"key": "target", "label": labels[target], "icon": icons[target]})
    if channel:
        ch_labels = {
            "comment": "پاسخ در کامنت",
            "direct": "پاسخ در دایرکت",
            "both": "کامنت و دایرکت هم‌زمان",
        }
        ch_icons = {"comment": "chat-left-text", "direct": "send", "both": "layers"}
        active_filters.append(
            {
                "key": "channel",
                "label": ch_labels.get(channel, channel),
                "icon": ch_icons.get(channel, "send"),
            }
        )
    if connection_id:
        conn_obj = connections.filter(pk=connection_id).first()
        if conn_obj:
            active_filters.append({"key": "connection", "label": f"@{conn_obj.username}", "icon": "instagram"})
    if status:
        active_filters.append(
            {
                "key": "status",
                "label": "فعال" if status == "active" else "غیرفعال",
                "icon": "check-circle" if status == "active" else "pause-circle",
            }
        )

    context = owner_context(request)
    context.update(
        {
            "rules": Paginator(queryset, 12).get_page(request.GET.get("page")),
            "connections": connections,
            "q": q,
            "selected_target": target,
            "selected_channel": channel,
            "selected_connection": connection_id,
            "selected_status": status,
            "total_count": stats["total"] or 0,
            "active_count": stats["active"] or 0,
            "comment_triggers_count": stats["comment_triggers"] or 0,
            "story_triggers_count": stats["story_triggers"] or 0,
            "direct_triggers_count": stats["direct_triggers"] or 0,
            "comment_count": stats["comment"] or 0,
            "direct_count": stats["direct"] or 0,
            "has_filters": bool(active_filters),
            "active_filters": active_filters,
            "querystring": querystring,
            "view_mode": view_mode,
        }
    )
    return render(request, "product/direct/automations/list.html", context)


@login_required()
def rule_create(request):
    return _rule_form(request)


@login_required()
def rule_edit(request, pk):
    rule = get_object_or_404(
        Automation.objects.prefetch_related("keywords", "comment_replies", "response_items__media_upload"),
        pk=pk,
        connection__owner=request.user,
    )
    return _rule_form(request, instance=rule)


@login_required()
@require_POST
def rule_toggle(request, pk):
    rule = get_object_or_404(Automation, pk=pk, connection__owner=request.user)
    if not rule.is_active:
        try:
            require_connection(rule.connection, "smart_reply")
        except ValidationError as error:
            messages.error(request, error.messages[0])
            return redirect("direct:plans")
    rule.is_active = not rule.is_active
    rule.save(update_fields=["is_active", "updated_at"])
    messages.success(request, "وضعیت پاسخ هوشمند تغییر کرد.")
    return redirect("direct:rules")


@login_required()
@require_POST
def rule_delete(request, pk):
    rule = get_object_or_404(Automation, pk=pk, connection__owner=request.user)
    if rule.executions.exists():
        messages.error(
            request,
            "این پاسخ هوشمند سابقهٔ اجرا دارد. برای حفظ لاگ‌ها آن را غیرفعال کنید.",
        )
    else:
        rule.delete()
        messages.success(request, "پاسخ هوشمند حذف شد.")
    return redirect("direct:rules")


# ==================== گزارش یکپارچه اجراها (پست، استوری و دایرکت) ====================


def _to_gregorian_dt(value):
    if value is None:
        return None
    dt = as_datetime(value)
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _format_jalali_dt(value) -> str:
    dt = _to_gregorian_dt(value)
    if not dt:
        return "—"
    local_dt = timezone.localtime(dt)
    return jdatetime.datetime.fromgregorian(datetime=local_dt).strftime("%Y/%m/%d · %H:%M")


def _build_unified_log_rows(user):
    """رویدادهای کامنت پست، ریپلای استوری و پیام دایرکت را در یک لیست یکپارچه و مرتب جمع می‌کند."""
    rows = []

    execs = (
        AutomationExecution.objects.filter(automation__connection__owner=user)
        .select_related("automation", "automation__connection", "event")
        .order_by("-created_at")[:300]
    )
    for ex in execs:
        dt = _to_gregorian_dt(ex.created_at)
        payload = ex.response_payload or {}
        reply_preview = payload.get("text") or payload.get("prompt_text") or ""
        if not reply_preview and isinstance(payload.get("items"), list) and payload["items"]:
            reply_preview = f"{len(payload['items'])} پیام ارسال شد"
        rows.append(
            {
                "uid": f"c-{ex.pk}",
                "ts": dt.timestamp() if dt else 0,
                "time_str": _format_jalali_dt(ex.created_at),
                "trigger": "post",
                "trigger_label": "کامنت پست",
                "trigger_icon": "grid-1x2-fill",
                "connection_id": str(ex.automation.connection_id),
                "page_username": ex.automation.connection.username,
                "rule_name": ex.automation.name,
                "customer": ex.event.customer_username or ex.event.customer_id or "کاربر اینستاگرام",
                "incoming_text": ex.event.text or "",
                "reply_summary": reply_preview or "پاسخ هوشمند",
                "status": ex.status,
                "status_label": ex.get_status_display(),
                "detail_json": json.dumps(payload, ensure_ascii=False, indent=2),
            }
        )

    dm_events = (
        IncomingDirectMessage.objects.filter(connection__owner=user)
        .select_related("connection")
        .order_by("-created_at")[:300]
    )
    for ev in dm_events:
        dt = _to_gregorian_dt(ev.created_at)
        resp = ev.response or {}
        is_story = resp.get("trigger") == "story_reply"
        ok = bool(resp.get("ok", True))
        items = resp.get("items") if isinstance(resp.get("items"), list) else []
        if items:
            first_txt = next((it.get("text") for it in items if it.get("text")), "")
            reply_summary = f"{len(items)} پیام" + (f" · {first_txt[:50]}" if first_txt else "")
        else:
            reply_summary = "ارسال پیام دایرکت"
        rows.append(
            {
                "uid": f"d-{ev.pk}",
                "ts": dt.timestamp() if dt else 0,
                "time_str": _format_jalali_dt(ev.created_at),
                "trigger": "story" if is_story else "direct",
                "trigger_label": "ریپلای استوری" if is_story else "پیام دایرکت",
                "trigger_icon": "play-circle-fill" if is_story else "chat-dots-fill",
                "connection_id": str(ev.connection_id),
                "page_username": ev.connection.username,
                "rule_name": resp.get("automation_name") or "پاسخ هوشمند",
                "customer": ev.sender_id or "کاربر اینستاگرام",
                "incoming_text": ev.text or "",
                "reply_summary": reply_summary,
                "status": "sent" if ok else "failed",
                "status_label": "ارسال شده" if ok else "ناموفق",
                "detail_json": json.dumps(resp, ensure_ascii=False, indent=2),
            }
        )

    rows.sort(key=lambda r: r["ts"], reverse=True)
    return rows


@login_required()
def logs(request):
    all_rows = _build_unified_log_rows(request.user)

    total_count = len(all_rows)
    sent_count = sum(1 for r in all_rows if r["status"] == "sent")
    pending_count = sum(1 for r in all_rows if r["status"] == "follow_required")
    failed_count = sum(1 for r in all_rows if r["status"] == "failed")
    post_count = sum(1 for r in all_rows if r["trigger"] == "post")
    story_count = sum(1 for r in all_rows if r["trigger"] == "story")
    direct_count = sum(1 for r in all_rows if r["trigger"] == "direct")

    q = request.GET.get("q", "").strip()
    trigger = request.GET.get("trigger", "").strip()
    if trigger not in ("post", "story", "direct"):
        trigger = ""
    status = request.GET.get("status", "").strip()
    if status not in ("sent", "follow_required", "failed"):
        status = ""
    connection_id = request.GET.get("connection", "").strip()
    if not connection_id.isdecimal():
        connection_id = ""
    view_mode = request.GET.get("view", "table").strip()
    if view_mode not in ("table", "grid"):
        view_mode = "table"

    filtered = all_rows
    if trigger:
        filtered = [r for r in filtered if r["trigger"] == trigger]
    if status:
        filtered = [r for r in filtered if r["status"] == status]
    if connection_id:
        filtered = [r for r in filtered if r["connection_id"] == connection_id]
    if q:
        q_low = q.casefold()
        filtered = [
            r
            for r in filtered
            if q_low in r["incoming_text"].casefold()
            or q_low in r["rule_name"].casefold()
            or q_low in r["page_username"].casefold()
            or q_low in r["customer"].casefold()
        ]

    connections = InstagramConnection.objects.filter(owner=request.user).exclude(
        status=InstagramConnection.Status.SIMULATED
    )
    query_params = request.GET.copy()
    query_params.pop("page", None)
    querystring = query_params.urlencode()

    active_filters = []
    if q:
        active_filters.append({"key": "q", "label": f'جستجو: "{q}"', "icon": "search"})
    if trigger:
        t_labels = {"post": "کامنت پست", "story": "ریپلای استوری", "direct": "پیام دایرکت"}
        t_icons = {"post": "grid-1x2-fill", "story": "play-circle-fill", "direct": "chat-dots-fill"}
        active_filters.append({"key": "trigger", "label": t_labels[trigger], "icon": t_icons[trigger]})
    if status:
        s_labels = {"sent": "ارسال شده", "follow_required": "در انتظار اقدام کاربر", "failed": "ناموفق"}
        active_filters.append({"key": "status", "label": s_labels[status], "icon": "check-circle"})
    if connection_id:
        conn_obj = connections.filter(pk=connection_id).first()
        if conn_obj:
            active_filters.append({"key": "connection", "label": f"@{conn_obj.username}", "icon": "instagram"})

    context = owner_context(request)
    context.update(
        {
            "logs_page": Paginator(filtered, 15).get_page(request.GET.get("page")),
            "connections": connections,
            "q": q,
            "selected_trigger": trigger,
            "selected_status": status,
            "selected_connection": connection_id,
            "view_mode": view_mode,
            "total_count": total_count,
            "sent_count": sent_count,
            "pending_count": pending_count,
            "failed_count": failed_count,
            "post_count": post_count,
            "story_count": story_count,
            "direct_count": direct_count,
            "has_filters": bool(active_filters),
            "active_filters": active_filters,
            "querystring": querystring,
        }
    )
    return render(request, "product/direct/automations/logs.html", context)


@login_required()
@require_POST
def upload_media(request):
    """فایل (تصویر/ویدیو/صوت/PDF) را بدون ذخیره روی سرور محلی مستقیم به BoxAPI آپلود می‌کند."""
    connection_id = request.POST.get("connection_id")
    kind = (request.POST.get("kind") or "").strip()
    uploaded_file = request.FILES.get("file")

    if not connection_id:
        return JsonResponse({"success": False, "message": "ابتدا پیج اینستاگرام را انتخاب کنید."}, status=400)
    if kind not in _MEDIA_ALLOWED_EXTS:
        return JsonResponse({"success": False, "message": "نوع فایل نامعتبر است."}, status=400)
    if not uploaded_file:
        return JsonResponse({"success": False, "message": "فایلی انتخاب نشده است."}, status=400)

    connection = get_object_or_404(InstagramConnection, pk=connection_id, owner=request.user)
    if not connection.instagram_user_id:
        return JsonResponse({"success": False, "message": "این پیج به اینستاگرام متصل نیست."}, status=400)

    file_size = uploaded_file.size
    file_ext = os.path.splitext(uploaded_file.name)[1].lower()
    max_size = _MEDIA_MAX_BYTES[kind]

    if file_size > max_size:
        max_mb = max_size // (1024 * 1024)
        return JsonResponse(
            {"success": False, "message": f"حجم فایل بیشتر از حد مجاز ({max_mb} مگابایت) است."},
            status=400,
        )

    if file_ext not in _MEDIA_ALLOWED_EXTS[kind]:
        allowed_str = "، ".join(_MEDIA_ALLOWED_EXTS[kind])
        return JsonResponse(
            {"success": False, "message": f"فرمت فایل مجاز نیست. فرمت‌های مجاز: {allowed_str}"},
            status=400,
        )

    if file_ext == ".mp4":
        mime = "audio/mp4" if kind == "audio" else "video/mp4"
    else:
        mime = _MIME_MAP.get(file_ext, "application/octet-stream")

    result = upload_file(username=connection.username, file_obj=uploaded_file, file_type=mime)
    if not result.get("success"):
        raw = result.get("raw") or {}
        raw_errors = raw.get("errors") or {}
        err = (
            (raw_errors.get("file") or [None])[0]
            or (raw_errors.get("type") or [None])[0]
            or raw.get("message")
            or "آپلود فایل به فضای ابری وین دایرکت ناموفق بود."
        )
        return JsonResponse({"success": False, "message": f"آپلود ناموفق: {err}"}, status=422)

    file_id = result.get("file_id")
    file_url = result.get("url")
    if not file_id or not file_url:
        return JsonResponse({"success": False, "message": "پاسخ سرور ابری نامعتبر است."}, status=500)

    media_upload = MediaUpload.objects.create(
        boxapi_file_id=file_id,
        boxapi_url=file_url,
        file_name=uploaded_file.name,
        file_size=file_size,
        file_kind=kind,
        status=MediaUpload.Status.PENDING,
    )

    return JsonResponse(
        {
            "success": True,
            "media_upload_id": media_upload.pk,
            "url": file_url,
            "file_id": file_id,
            "file_name": uploaded_file.name,
            "file_size": file_size,
            "file_size_display": media_upload.get_size_display(),
            "kind": kind,
        }
    )


@login_required()
@require_POST
def delete_media(request, pk):
    """فایل آپلودشده را بلافاصله از فضای ابری BoxAPI و دیتابیس حذف می‌کند."""
    media = get_object_or_404(MediaUpload, pk=pk)

    # کنترل مالکیت: اگر به قانونی متصل است باید متعلق به همین کاربر باشد
    attached_to_other = (
        AutomationResponseItem.objects.filter(media_upload=media)
        .exclude(automation__connection__owner=request.user)
        .exists()
    )
    if attached_to_other:
        return JsonResponse({"success": False, "message": "دسترسی غیرمجاز."}, status=403)

    cloud_deleted = delete_file(media.boxapi_file_id)
    media.delete()
    return JsonResponse({"success": True, "cloud_deleted": cloud_deleted})
