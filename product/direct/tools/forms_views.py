"""ویوهای مدرن استودیوی فرم‌ساز مکالمه‌ای، جدول دیتابیسی پاسخ‌نامه‌ها و خروجی اکسل."""

from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from product.direct.connections.models import InstagramConnection
from product.direct.subscriptions.access import require_connection
from .forms_exports import (
    _build_unified_columns,
    _extract_item_answers,
    export_submissions,  # noqa: F401
)
from .models import ConversationForm, FormQuestion, FormSubmission
from .forms_queries import _submissions

MAX_FORM_QUESTIONS = 20
DEFAULT_ALREADY_SUBMITTED_TEXT = "شما قبلاً این فرم را تکمیل کرده‌اید."

_KIND_ICONS = {
    FormQuestion.Kind.TEXT: "bi-fonts",
    FormQuestion.Kind.NUMBER: "bi-123",
    FormQuestion.Kind.EMAIL: "bi-envelope",
    FormQuestion.Kind.PHONE: "bi-telephone",
    FormQuestion.Kind.CHOICE: "bi-ui-radios",
}


def _parse_questions_json(raw_json: str) -> list[dict]:
    raw_json = (raw_json or "").strip()
    if not raw_json:
        raise ValidationError("حداقل یک سؤال برای فرم اضافه کنید.")
    try:
        parsed = json.loads(raw_json)
    except ValueError:
        raise ValidationError("ساختار سؤال‌های فرم نامعتبر است.")

    if not isinstance(parsed, list) or not parsed:
        raise ValidationError("حداقل یک سؤال برای فرم اضافه کنید.")
    if len(parsed) > MAX_FORM_QUESTIONS:
        raise ValidationError(f"حداکثر {MAX_FORM_QUESTIONS} سؤال در هر فرم مجاز است.")

    valid_kinds = {c[0] for c in FormQuestion.Kind.choices}
    cleaned: list[dict] = []

    for idx, q in enumerate(parsed, start=1):
        if not isinstance(q, dict):
            continue
        prompt = str(q.get("prompt") or "").strip()
        if not prompt:
            raise ValidationError(f"متن سؤال شماره {idx} نمی‌تواند خالی باشد.")
        if len(prompt) > 500:
            raise ValidationError(f"متن سؤال شماره {idx} بیشتر از ۵۰۰ کاراکتر است.")
        kind = str(q.get("kind") or FormQuestion.Kind.TEXT).strip()
        if kind not in valid_kinds:
            raise ValidationError(f"نوع پاسخ سؤال شماره {idx} نامعتبر است.")

        options_text = ""
        if kind == FormQuestion.Kind.CHOICE:
            raw_opts = str(q.get("options") or "")
            opts = [line.strip() for line in raw_opts.splitlines() if line.strip()]
            if not 2 <= len(opts) <= 10:
                raise ValidationError(
                    f"سؤال انتخابی شماره {idx} باید بین ۲ تا ۱۰ گزینه (هر گزینه در یک خط) داشته باشد."
                )
            options_text = "\n".join(opts)

        cleaned.append(
            {
                "position": idx,
                "prompt": prompt,
                "kind": kind,
                "options": options_text,
            }
        )

    if not cleaned:
        raise ValidationError("حداقل یک سؤال معتبر اضافه کنید.")
    return cleaned


def _serialize_questions(form_obj: ConversationForm) -> list[dict]:
    return [
        {
            "position": idx,
            "prompt": q.prompt,
            "kind": q.kind,
            "options": q.options or "",
        }
        for idx, q in enumerate(form_obj.questions.order_by("position", "pk"), start=1)
    ]


@login_required(login_url="accounts:login")
def asset_list(request, kind="forms"):
    """لیست مدرن فرم‌های مکالمه‌ای با فیلتر AJAX و سوییچ زنده کارت/جدول."""
    base_qs = ConversationForm.objects.filter(connection__owner=request.user)
    stats = base_qs.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        total_submissions=Count("submissions", distinct=True),
    )

    queryset = (
        base_qs.select_related("connection")
        .annotate(
            questions_count=Count("questions", distinct=True),
            submissions_count=Count("submissions", distinct=True),
            completed_count=Count(
                "submissions",
                filter=Q(submissions__status=FormSubmission.Status.COMPLETED),
                distinct=True,
            ),
        )
        .order_by("-created_at", "-pk")
    )

    q = request.GET.get("q", "").strip()
    if q:
        queryset = queryset.filter(
            Q(name__icontains=q) | Q(connection__username__icontains=q)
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
        "forms_page": Paginator(queryset, 12).get_page(request.GET.get("page")),
        "connections": connections,
        "q": q,
        "selected_connection": connection_id,
        "selected_status": status,
        "view_mode": view_mode,
        "total_count": stats["total"] or 0,
        "active_count": stats["active"] or 0,
        "total_submissions_count": stats["total_submissions"] or 0,
        "has_filters": bool(q or connection_id or status),
        "active_filters": [
            *( [{"label": f'جستجو: "{q}"', "icon": "search"}] if q else [] ),
            *( [{"label": "فعال" if status == "active" else "غیرفعال", "icon": "check-circle"}] if status else [] ),
        ],
        "querystring": query_params.urlencode(),
    }
    return render(request, "product/direct/tools/forms/list.html", context)


@login_required(login_url="accounts:login")
def asset_edit(request, kind="forms", pk=None):
    """استودیوی ساخت و ویرایش فرم مکالمه‌ای با پیش‌نمایش زنده و تنظیمات ثبت رکورد."""
    instance = (
        get_object_or_404(ConversationForm, pk=pk, connection__owner=request.user)
        if pk
        else None
    )
    connections = list(
        InstagramConnection.objects.filter(
            owner=request.user,
            status=InstagramConnection.Status.CONNECTED,
        ).order_by("-created_at")
    )

    valid_dup_policies = {c[0] for c in ConversationForm.DuplicatePolicy.choices}
    valid_timeouts = {c[0] for c in ConversationForm.TIMEOUT_CHOICES}

    error_message = ""
    posted_questions = None
    name_val = instance.name if instance else ""
    completion_val = (
        instance.completion_text
        if instance
        else "پاسخ‌های شما با موفقیت ثبت شد. همکاران ما به زودی با شما تماس می‌گیرند."
    )
    cancel_val = instance.cancel_keyword if instance else "لغو"
    save_incomplete_val = bool(instance.save_incomplete) if instance else False
    duplicate_policy_val = (
        instance.duplicate_policy
        if instance
        else ConversationForm.DuplicatePolicy.NEW_RECORD
    )
    already_submitted_val = (
        (instance.already_submitted_text or "").strip()
        if instance
        else DEFAULT_ALREADY_SUBMITTED_TEXT
    ) or DEFAULT_ALREADY_SUBMITTED_TEXT
    session_timeout_val = instance.session_timeout_minutes if instance else 60
    selected_conn_id = (
        instance.connection_id
        if instance
        else (connections[0].pk if len(connections) == 1 else None)
    )

    if request.method == "POST":
        name_val = (request.POST.get("name") or "").strip()
        completion_val = (request.POST.get("completion_text") or "").strip()
        cancel_val = (request.POST.get("cancel_keyword") or "لغو").strip()[:50] or "لغو"
        save_incomplete_val = request.POST.get("save_incomplete") in ("on", "true", "1", "yes")
        raw_dup_policy = (
            request.POST.get("duplicate_policy")
            or ConversationForm.DuplicatePolicy.NEW_RECORD
        ).strip()
        duplicate_policy_val = (
            raw_dup_policy
            if raw_dup_policy in valid_dup_policies
            else ConversationForm.DuplicatePolicy.NEW_RECORD
        )
        already_submitted_val = (
            (request.POST.get("already_submitted_text") or "").strip()[:500]
            or DEFAULT_ALREADY_SUBMITTED_TEXT
        )
        raw_timeout = (request.POST.get("session_timeout_minutes") or "60").strip()
        if raw_timeout.isdigit() and int(raw_timeout) in valid_timeouts:
            session_timeout_val = int(raw_timeout)
        else:
            session_timeout_val = 60

        raw_conn = (request.POST.get("connection") or "").strip()
        raw_q_json = request.POST.get("questions_json") or ""

        try:
            posted_questions = json.loads(raw_q_json) if raw_q_json.strip() else []
        except ValueError:
            posted_questions = []

        try:
            if not name_val:
                raise ValidationError("نام فرم را وارد کنید.")
            if not completion_val:
                raise ValidationError("پیام پایان فرم را وارد کنید.")
            if raw_dup_policy and raw_dup_policy not in valid_dup_policies:
                raise ValidationError("سیاست ثبت مجدد فرم نامعتبر است.")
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

            require_connection(conn_obj, "forms")
            cleaned_questions = _parse_questions_json(raw_q_json)
        except ValidationError as exc:
            error_message = exc.messages[0] if exc.messages else str(exc)
        else:
            with transaction.atomic():
                if instance is None:
                    form_obj = ConversationForm.objects.create(
                        connection=conn_obj,
                        name=name_val,
                        completion_text=completion_val[:1000],
                        cancel_keyword=cancel_val,
                        save_incomplete=save_incomplete_val,
                        duplicate_policy=duplicate_policy_val,
                        already_submitted_text=already_submitted_val,
                        session_timeout_minutes=session_timeout_val,
                        is_active=True,
                    )
                else:
                    form_obj = instance
                    form_obj.connection = conn_obj
                    form_obj.name = name_val
                    form_obj.completion_text = completion_val[:1000]
                    form_obj.cancel_keyword = cancel_val
                    form_obj.save_incomplete = save_incomplete_val
                    form_obj.duplicate_policy = duplicate_policy_val
                    form_obj.already_submitted_text = already_submitted_val
                    form_obj.session_timeout_minutes = session_timeout_val
                    form_obj.save(
                        update_fields=[
                            "connection",
                            "name",
                            "completion_text",
                            "cancel_keyword",
                            "save_incomplete",
                            "duplicate_policy",
                            "already_submitted_text",
                            "session_timeout_minutes",
                            "updated_at",
                        ]
                    )

                form_obj.questions.all().delete()
                FormQuestion.objects.bulk_create(
                    [
                        FormQuestion(
                            form=form_obj,
                            position=q["position"],
                            prompt=q["prompt"],
                            kind=q["kind"],
                            options=q["options"],
                        )
                        for q in cleaned_questions
                    ]
                )

            messages.success(request, "فرم مکالمه‌ای با موفقیت ذخیره شد.")
            return redirect("direct:asset_list", kind="forms")

    existing_questions = (
        posted_questions
        if posted_questions is not None
        else (_serialize_questions(instance) if instance else [])
    )
    connections_meta = {
        str(c.pk): {"username": c.username, "avatar_url": c.profile_picture.url if c.profile_picture else ""}
        for c in connections
    }

    context = {
        "noindex": True,
        "editing": instance is not None,
        "form_obj": instance,
        "name_val": name_val,
        "completion_val": completion_val,
        "cancel_val": cancel_val,
        "save_incomplete_val": save_incomplete_val,
        "duplicate_policy_val": duplicate_policy_val,
        "already_submitted_val": already_submitted_val,
        "session_timeout_val": session_timeout_val,
        "duplicate_policies": ConversationForm.DuplicatePolicy.choices,
        "timeout_choices": ConversationForm.TIMEOUT_CHOICES,
        "selected_conn_id": selected_conn_id,
        "connections": connections,
        "single_connection": connections[0] if len(connections) == 1 else None,
        "connections_meta_json": json.dumps(connections_meta, ensure_ascii=False),
        "existing_questions_json": json.dumps(existing_questions, ensure_ascii=False),
        "question_kinds": FormQuestion.Kind.choices,
        "max_questions": MAX_FORM_QUESTIONS,
        "error_message": error_message,
    }
    return render(request, "product/direct/tools/forms/editor.html", context)


@login_required(login_url="accounts:login")
@require_POST
def asset_toggle(request, kind="forms", pk=None):
    form_obj = get_object_or_404(ConversationForm, pk=pk, connection__owner=request.user)
    form_obj.is_active = not form_obj.is_active
    form_obj.save(update_fields=["is_active", "updated_at"])
    messages.success(
        request,
        "فرم فعال شد." if form_obj.is_active else "فرم غیرفعال شد.",
    )
    return redirect("direct:asset_list", kind="forms")


@login_required(login_url="accounts:login")
@require_POST
def asset_delete(request, kind="forms", pk=None):
    form_obj = get_object_or_404(ConversationForm, pk=pk, connection__owner=request.user)
    form_obj.delete()
    messages.success(request, "فرم حذف شد.")
    return redirect("direct:asset_list", kind="forms")


@login_required(login_url="accounts:login")
def submissions(request, pk):
    """جدول دیتابیسی یکپارچه پاسخ‌نامه‌های فرم با ستون‌های پویا، جستجو، مدیریت ستون‌ها و حذف دسته‌جمعی."""
    form, items_qs, status = _submissions(request, pk)
    q = (request.GET.get("q") or "").strip()

    sort = (request.GET.get("sort") or "newest").strip()
    if sort == "oldest":
        items_qs = items_qs.order_by("created_at", "pk")
    elif sort == "completed":
        items_qs = items_qs.order_by("-completed_at", "-created_at", "-pk")
    else:
        sort = "newest"
        items_qs = items_qs.order_by("-created_at", "-pk")

    raw_per_page = (request.GET.get("per_page") or "25").strip()
    per_page = int(raw_per_page) if raw_per_page in ("25", "50", "100") else 25

    all_subs = FormSubmission.objects.filter(form=form, connection__owner=request.user)
    stats = all_subs.aggregate(
        total=Count("id"),
        completed=Count("id", filter=Q(status=FormSubmission.Status.COMPLETED)),
        in_progress=Count("id", filter=Q(status=FormSubmission.Status.ACTIVE)),
        cancelled=Count("id", filter=Q(status=FormSubmission.Status.CANCELLED)),
    )

    # ساخت ستون‌های یکپارچه (دقیقاً مطابق منطق اکسل، بدون تکرار پس از ویرایش فرم)
    unified_columns = _build_unified_columns(form, list(all_subs.only("id", "schema")))
    table_columns = [
        {
            "col_key": f"q_{idx}",
            "label": col["label"],
            "kind": col["kind"],
            "icon": _KIND_ICONS.get(col["kind"], "bi-fonts"),
            "is_archived": col["is_archived"],
            "raw_key": col["key"],
        }
        for idx, col in enumerate(unified_columns, start=1)
    ]

    page_obj = Paginator(items_qs, per_page).get_page(request.GET.get("page"))
    start_idx = page_obj.start_index() if page_obj.paginator.count else 0

    for offset, sub in enumerate(page_obj.object_list):
        sub.row_number = start_idx + offset
        answers_map = _extract_item_answers(sub)
        sub.cells = [
            {
                "col_key": col["col_key"],
                "value": answers_map.get(col["raw_key"]),
                "kind": col["kind"],
                "copyable": col["kind"] in (FormQuestion.Kind.PHONE, FormQuestion.Kind.EMAIL)
                and bool(answers_map.get(col["raw_key"])),
            }
            for col in table_columns
        ]

        questions = (sub.schema or {}).get("questions", [])
        qa_list = [
            {
                "index": i + 1,
                "prompt": item_q.get("prompt", ""),
                "answer": sub.answers[i] if i < len(sub.answers) else "بدون پاسخ",
            }
            for i, item_q in enumerate(questions)
        ]
        sub.qa_json = json.dumps(qa_list, ensure_ascii=False)

    query_params = request.GET.copy()
    query_params.pop("page", None)
    export_params = request.GET.copy()
    for drop_k in ("page", "sort", "per_page", "view"):
        export_params.pop(drop_k, None)

    return render(
        request,
        "product/direct/tools/forms/submissions.html",
        {
            "obj": form,
            "page_obj": page_obj,
            "table_columns": table_columns,
            "status": status,
            "q": q,
            "sort": sort,
            "per_page": per_page,
            "per_page_choices": (25, 50, 100),
            "statuses": FormSubmission.Status.choices,
            "total_count": stats["total"] or 0,
            "filtered_count": page_obj.paginator.count,
            "completed_count": stats["completed"] or 0,
            "in_progress_count": stats["in_progress"] or 0,
            "cancelled_count": stats["cancelled"] or 0,
            "has_filters": bool(q or status),
            "querystring": query_params.urlencode(),
            "export_querystring": export_params.urlencode(),
            "noindex": True,
        },
    )


@login_required(login_url="accounts:login")
@require_POST
def submission_delete(request, pk):
    """حذف تکی یک پاسخ‌نامه از جدول دیتابیسی."""
    sub = get_object_or_404(
        FormSubmission.objects.select_related("form"),
        pk=pk,
        connection__owner=request.user,
    )
    form_pk = sub.form_id
    sub.delete()
    messages.success(request, "رکورد پاسخ‌نامه با موفقیت حذف شد.")
    return redirect("direct:submissions", pk=form_pk)


@login_required(login_url="accounts:login")
@require_POST
def submissions_bulk_delete(request, pk):
    """حذف دسته‌جمعی پاسخ‌نامه‌های انتخاب‌شده در جدول دیتابیسی."""
    form = get_object_or_404(ConversationForm, pk=pk, connection__owner=request.user)
    raw_ids = request.POST.getlist("selected_ids")
    ids = [int(x) for x in raw_ids if str(x).isdigit()]
    if ids:
        deleted_count, _ = FormSubmission.objects.filter(
            form=form,
            connection__owner=request.user,
            pk__in=ids,
        ).delete()
        if deleted_count:
            messages.success(request, f"{deleted_count} رکورد پاسخ‌نامه با موفقیت حذف شد.")
    return redirect("direct:submissions", pk=form.pk)


@login_required(login_url="accounts:login")
def submission_detail(request, pk):
    """نمایش جزئیات سؤال‌ها و پاسخ‌های ثبت‌شده برای یک پاسخ‌نامه."""
    obj = get_object_or_404(
        FormSubmission.objects.select_related("form", "connection"),
        pk=pk,
        connection__owner=request.user,
    )
    rows = [
        {
            "index": i + 1,
            "prompt": q["prompt"],
            "kind": q.get("kind", "text"),
            "answer": obj.answers[i] if i < len(obj.answers) else "بدون پاسخ",
        }
        for i, q in enumerate((obj.schema or {}).get("questions", []))
    ]
    return render(
        request,
        "product/direct/tools/forms/submission_detail.html",
        {"obj": obj, "rows": rows, "noindex": True},
    )
