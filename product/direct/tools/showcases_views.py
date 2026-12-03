"""ویوهای استودیوی مدرن ویترین‌ساز (لیست، ساخت/ویرایش تا ۱۰ کارت اسلایدی با آپلود ابری BoxAPI)."""

from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.core.validators import URLValidator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from product.direct.automations.models import MediaUpload
from product.direct.connections.models import InstagramConnection
from product.direct.constants import MAX_BUTTONS_PER_MESSAGE
from product.direct.tools.models import Showcase, ShowcaseCard
from product.direct.subscriptions.access import require_connection

MAX_SHOWCASE_CARDS = 10
_URL_VALIDATOR = URLValidator(schemes=["http", "https"])


def _parse_cards_json(raw_json: str) -> list[dict]:
    """آرایه JSON کارت‌های ویترین (۱ تا ۱۰ کارت) را اعتبارسنجی و پاک‌سازی می‌کند."""
    raw_json = (raw_json or "").strip()
    if not raw_json:
        raise ValidationError("حداقل یک کارت برای ویترین اضافه کنید.")
    try:
        parsed = json.loads(raw_json)
    except ValueError:
        raise ValidationError("ساختار کارت‌های ویترین نامعتبر است.")

    if not isinstance(parsed, list) or not parsed:
        raise ValidationError("حداقل یک کارت برای ویترین اضافه کنید.")
    if len(parsed) > MAX_SHOWCASE_CARDS:
        raise ValidationError(f"حداکثر {MAX_SHOWCASE_CARDS} کارت در هر ویترین مجاز است.")

    cleaned: list[dict] = []
    for idx, raw_card in enumerate(parsed, start=1):
        if not isinstance(raw_card, dict):
            continue
        title = str(raw_card.get("title") or "").strip()
        if not title:
            raise ValidationError(f"عنوان کارت شماره {idx} نمی‌تواند خالی باشد.")
        if len(title) > 80:
            raise ValidationError(f"عنوان کارت شماره {idx} حداکثر ۸۰ کاراکتر می‌تواند باشد.")

        subtitle = str(raw_card.get("subtitle") or "").strip()[:80]

        media_obj = None
        media_id = raw_card.get("media_upload_id")
        if media_id and str(media_id).isdigit():
            media_obj = MediaUpload.objects.filter(pk=int(media_id), file_kind="image").first()

        image_url = str(raw_card.get("image_url") or "").strip()
        if not media_obj and image_url:
            try:
                _URL_VALIDATOR(image_url)
            except ValidationError:
                raise ValidationError(f"لینک تصویر کارت شماره {idx} نامعتبر است.")

        raw_buttons = raw_card.get("buttons") or []
        if not isinstance(raw_buttons, list):
            raw_buttons = []
        cleaned_buttons = []
        for b_idx, btn in enumerate(raw_buttons[:MAX_BUTTONS_PER_MESSAGE], start=1):
            if not isinstance(btn, dict):
                continue
            b_title = str(btn.get("title") or "").strip()
            if not b_title:
                raise ValidationError(f"عنوان دکمه شماره {b_idx} در کارت {idx} خالی است.")
            has_url = bool(btn.get("has_url"))
            b_url = str(btn.get("url") or "").strip()
            if has_url:
                if not b_url:
                    raise ValidationError(f"لینک دکمه «{b_title}» در کارت {idx} را وارد کنید.")
                try:
                    _URL_VALIDATOR(b_url)
                except ValidationError:
                    raise ValidationError(f"نشانی لینک دکمه «{b_title}» در کارت {idx} نامعتبر است.")
            cleaned_buttons.append(
                {
                    "title": b_title[:20],
                    "has_url": has_url,
                    "url": b_url if has_url else "",
                }
            )

        cleaned.append(
            {
                "position": idx,
                "title": title,
                "subtitle": subtitle,
                "media_upload": media_obj,
                "image_url": "" if media_obj else image_url,
                "buttons": cleaned_buttons,
            }
        )

    if not cleaned:
        raise ValidationError("حداقل یک کارت معتبر اضافه کنید.")
    return cleaned


def _serialize_cards(showcase: Showcase) -> list[dict]:
    result = []
    for idx, card in enumerate(showcase.cards.select_related("media_upload").order_by("position", "pk"), start=1):
        media = card.media_upload
        result.append(
            {
                "position": idx,
                "title": card.title,
                "subtitle": card.subtitle or "",
                "media_upload_id": media.pk if media else None,
                "image_url": card.get_image_url(),
                "file_name": media.file_name if media else "",
                "buttons": card.get_normalized_buttons(),
            }
        )
    return result


@login_required(login_url="accounts:login")
def asset_list(request, kind="showcases"):
    """لیست مدرن ویترین‌ها با فیلتر AJAX و سوییچ زنده کارت/جدول."""
    base_qs = Showcase.objects.filter(connection__owner=request.user)
    stats = base_qs.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        total_cards=Count("cards"),
    )

    queryset = (
        base_qs.select_related("connection")
        .prefetch_related("cards__media_upload")
        .annotate(cards_count=Count("cards", distinct=True))
        .order_by("-created_at", "-pk")
    )

    q = request.GET.get("q", "").strip()
    if q:
        queryset = queryset.filter(
            Q(name__icontains=q) | Q(connection__username__icontains=q) | Q(cards__title__icontains=q)
        ).distinct()

    connection_id = request.GET.get("connection", "").strip()
    if connection_id.isdecimal():
        queryset = queryset.filter(connection_id=connection_id)
    else:
        connection_id = ""

    status = request.GET.get("status", "").strip()
    if status == "active":
        queryset = queryset.filter(is_active=True)
    elif status == "inactive":
        queryset = queryset.filter(is_active=False)
    else:
        status = ""

    view_mode = request.GET.get("view", "grid").strip()
    if view_mode not in ("grid", "table"):
        view_mode = "grid"

    connections = InstagramConnection.objects.filter(owner=request.user).exclude(
        status=InstagramConnection.Status.SIMULATED
    )

    query_params = request.GET.copy()
    query_params.pop("page", None)

    context = {
        "noindex": True,
        "showcases": Paginator(queryset, 12).get_page(request.GET.get("page")),
        "connections": connections,
        "q": q,
        "selected_connection": connection_id,
        "selected_status": status,
        "view_mode": view_mode,
        "total_count": stats["total"] or 0,
        "active_count": stats["active"] or 0,
        "total_cards_count": stats["total_cards"] or 0,
        "has_filters": bool(q or connection_id or status),
        "active_filters": [
            *( [{"label": f'جستجو: "{q}"', "icon": "search"}] if q else [] ),
            *( [{"label": "فعال" if status == "active" else "غیرفعال", "icon": "check-circle"}] if status else [] ),
        ],
        "querystring": query_params.urlencode(),
    }
    return render(request, "product/direct/tools/showcases/list.html", context)


@login_required(login_url="accounts:login")
def asset_edit(request, kind="showcases", pk=None):
    """استودیوی ساخت و ویرایش ویترین (تا ۱۰ کارت اسلایدی با آپلود ابری BoxAPI و تا ۳ دکمه)."""
    instance = (
        get_object_or_404(Showcase, pk=pk, connection__owner=request.user)
        if pk
        else None
    )
    connections = list(
        InstagramConnection.objects.filter(
            owner=request.user,
            status=InstagramConnection.Status.CONNECTED,
        ).order_by("-created_at")
    )

    error_message = ""
    posted_cards = None
    name_val = instance.name if instance else ""
    selected_conn_id = instance.connection_id if instance else (connections[0].pk if len(connections) == 1 else None)

    if request.method == "POST":
        name_val = (request.POST.get("name") or "").strip()
        raw_conn = (request.POST.get("connection") or "").strip()
        raw_cards_json = request.POST.get("cards_json") or ""

        try:
            posted_cards = json.loads(raw_cards_json) if raw_cards_json.strip() else []
        except ValueError:
            posted_cards = []

        try:
            if not name_val:
                raise ValidationError("نام ویترین را وارد کنید.")
            if not raw_conn.isdigit():
                raise ValidationError("لطفاً یک پیج اینستاگرام متصل انتخاب کنید.")
            conn_obj = InstagramConnection.objects.filter(
                pk=int(raw_conn),
                owner=request.user,
                status=InstagramConnection.Status.CONNECTED,
            ).first()
            if not conn_obj:
                raise ValidationError("پیج انتخاب‌شده معتبر یا متصل نیست.")
            selected_conn_id = conn_obj.pk

            require_connection(conn_obj, "showcases")
            cleaned_cards = _parse_cards_json(raw_cards_json)
        except ValidationError as exc:
            error_message = exc.messages[0] if exc.messages else str(exc)
        else:
            with transaction.atomic():
                if instance is None:
                    showcase = Showcase.objects.create(
                        connection=conn_obj,
                        name=name_val,
                        is_active=True,
                    )
                else:
                    showcase = instance
                    showcase.connection = conn_obj
                    showcase.name = name_val
                    showcase.save(update_fields=["connection", "name", "updated_at"])

                showcase.cards.all().delete()
                card_objs = []
                for idx, c in enumerate(cleaned_cards, start=1):
                    media = c["media_upload"]
                    if media:
                        media.mark_attached()
                    first_btn = c["buttons"][0] if c["buttons"] else {}
                    card_objs.append(
                        ShowcaseCard(
                            showcase=showcase,
                            position=idx,
                            title=c["title"],
                            subtitle=c["subtitle"],
                            media_upload=media,
                            image_url=c["image_url"],
                            buttons=c["buttons"],
                            button_title=first_btn.get("title", "")[:20],
                            button_url=first_btn.get("url", ""),
                        )
                    )
                ShowcaseCard.objects.bulk_create(card_objs)

            messages.success(request, "ویترین با موفقیت ذخیره شد.")
            return redirect("direct:asset_list", kind="showcases")

    existing_cards = (
        posted_cards
        if posted_cards is not None
        else (_serialize_cards(instance) if instance else [])
    )
    connections_meta = {
        str(c.pk): {
            "username": c.username,
            "avatar_url": c.profile_picture.url if c.profile_picture else "",
        }
        for c in connections
    }

    context = {
        "noindex": True,
        "editing": instance is not None,
        "showcase": instance,
        "name_val": name_val,
        "selected_conn_id": selected_conn_id,
        "connections": connections,
        "single_connection": connections[0] if len(connections) == 1 else None,
        "connections_meta_json": json.dumps(connections_meta, ensure_ascii=False),
        "existing_cards_json": json.dumps(existing_cards, ensure_ascii=False),
        "max_cards": MAX_SHOWCASE_CARDS,
        "max_buttons": MAX_BUTTONS_PER_MESSAGE,
        "error_message": error_message,
    }
    return render(request, "product/direct/tools/showcases/editor.html", context)


@login_required(login_url="accounts:login")
@require_POST
def asset_toggle(request, kind="showcases", pk=None):
    showcase = get_object_or_404(Showcase, pk=pk, connection__owner=request.user)
    showcase.is_active = not showcase.is_active
    showcase.save(update_fields=["is_active", "updated_at"])
    messages.success(
        request,
        "ویترین فعال شد." if showcase.is_active else "ویترین غیرفعال شد.",
    )
    return redirect("direct:asset_list", kind="showcases")


@login_required(login_url="accounts:login")
@require_POST
def asset_delete(request, kind="showcases", pk=None):
    showcase = get_object_or_404(Showcase, pk=pk, connection__owner=request.user)
    showcase.delete()
    messages.success(request, "ویترین حذف شد.")
    return redirect("direct:asset_list", kind="showcases")
