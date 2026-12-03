"""ویوهای مدیریت لیست پیج‌های رسمی متصل اینستاگرام، همگام‌سازی سبک get_profile و قطع اتصال."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from product.direct.common.boxapi import delete_account, get_profile, set_account_active
from product.direct.common.cache_store import clear_boxapi_accounts_cache
from product.direct.common.context import owner_context
from product.direct.connections.models import InstagramConnection
from product.direct.connections.services import active_connections_count
from product.direct.subscriptions.services import (
    account_for,
    current_period,
    period_page_quotas,
)


@login_required(login_url="accounts:login")
@require_http_methods(["GET", "POST"])
def connections(request):
    """نمایش لیست پیج‌های رسمی متصل با ظرفیت اقتصادی/حرفه‌ای، فالوور و هشدار عدم تطابق."""
    if request.method == "POST":
        messages.info(
            request,
            "حساب آزمایشی حذف شده است. لطفاً پیج اینستاگرام را از دکمهٔ «اتصال رسمی اینستاگرام» اضافه کنید.",
        )
        return redirect("direct:connections")

    base_qs = (
        InstagramConnection.objects.filter(owner=request.user)
        .exclude(status=InstagramConnection.Status.SIMULATED)
        .annotate(rule_count=Count("automations", distinct=True))
        .order_by("-created_at")
    )

    search_q = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "all").strip()
    view_mode = request.GET.get("view", "table").strip()
    if view_mode not in ("table", "grid"):
        view_mode = "table"

    filtered_qs = base_qs
    if search_q:
        filtered_qs = filtered_qs.filter(
            Q(username__icontains=search_q) | Q(instagram_user_id__icontains=search_q)
        )
    if status_filter in (
        InstagramConnection.Status.CONNECTED,
        InstagramConnection.Status.DISCONNECTED,
    ):
        filtered_qs = filtered_qs.filter(status=status_filter)
    else:
        status_filter = "all"

    period = current_period(request.user)
    quotas = period_page_quotas(period)
    allowed_pages = quotas["max_pages"]
    sub_account = account_for(request.user)

    active_count = active_connections_count(request.user)
    disconnected_count = base_qs.filter(status=InstagramConnection.Status.DISCONNECTED).count()
    total_count = base_qs.count()
    total_rules_count = (
        InstagramConnection.objects.filter(owner=request.user)
        .exclude(status=InstagramConnection.Status.SIMULATED)
        .aggregate(total=Count("automations"))["total"]
        or 0
    )

    has_active_subscription = period is not None
    can_add_connection = has_active_subscription and active_count < allowed_pages

    context = owner_context(request)
    context.update(
        {
            "connections": filtered_qs,
            "total_connections_count": total_count,
            "allowed_pages": allowed_pages,
            "allowed_economy_pages": quotas["economy_pages"],
            "allowed_pro_pages": quotas["pro_pages"],
            "pending_mismatch_penalty": sub_account.pending_mismatch_penalty,
            "has_active_subscription": has_active_subscription,
            "active_connections_count": active_count,
            "disconnected_connections_count": disconnected_count,
            "total_rules_count": total_rules_count,
            "can_add_connection": can_add_connection,
            "search_q": search_q,
            "status_filter": status_filter,
            "view_mode": view_mode,
        }
    )
    return render(request, "product/direct/connections/list.html", context)


@login_required(login_url="accounts:login")
@require_POST
def connection_toggle(request, pk):
    """قطع یا اتصال مجدد پیج با آزادسازی جایگاه در سرور ابری."""
    with transaction.atomic():
        connection = get_object_or_404(
            InstagramConnection.objects.select_for_update(),
            pk=pk,
            owner=request.user,
        )
        if connection.status == InstagramConnection.Status.DISCONNECTED:
            period = current_period(request.user)
            allowed_pages = int(period.capabilities.get("max_pages", 0)) if period else 0
            if not period or active_connections_count(request.user) >= allowed_pages:
                messages.error(request, "سقف پیج‌های فعال در اشتراک شما تکمیل است.")
                return redirect("direct:connections")

            messages.info(
                request,
                f"در حال انتقال به اتصال رسمی اینستاگرام برای فعال‌سازی مجدد @{connection.username}...",
            )
            return redirect("direct:instagram_connect")
        else:
            if connection.instagram_user_id:
                removed = delete_account(connection.instagram_user_id)
                if not removed:
                    set_account_active(connection.instagram_user_id, False)
                clear_boxapi_accounts_cache()
            connection.status = InstagramConnection.Status.DISCONNECTED
            connection.save(update_fields=["status", "updated_at"])
            messages.warning(
                request,
                f"اتصال پیج @{connection.username} قطع و از سرور ابری آزاد شد. تمام قوانین و ابزارهای شما حفظ شده‌اند.",
            )
    return redirect("direct:connections")


@login_required(login_url="accounts:login")
@require_POST
def connection_sync(request, pk):
    """درخواست سبک get_profile برای به‌روزرسانی تصویر پروفایل و تعداد فالوور همین یک پیج."""
    connection = get_object_or_404(
        InstagramConnection,
        pk=pk,
        owner=request.user,
    )
    if connection.instagram_user_id and get_profile(connection.instagram_user_id):
        messages.success(
            request,
            f"درخواست همگام‌سازی پروفایل و فالوورهای @{connection.username} ثبت شد؛ تا چند ثانیه دیگر به‌روزرسانی می‌شود.",
        )
    else:
        messages.warning(
            request,
            f"ارسال درخواست همگام‌سازی برای @{connection.username} ممکن نشد؛ لطفاً کمی بعد دوباره تلاش کنید.",
        )
    return redirect("direct:connections")


@login_required(login_url="accounts:login")
@require_POST
def connections_sync_all(request):
    """درخواست سبک get_profile برای تمامی پیج‌های متصل همین کاربر."""
    user_conns = list(
        InstagramConnection.objects.filter(
            owner=request.user,
            status=InstagramConnection.Status.CONNECTED,
        ).exclude(instagram_user_id__isnull=True)
    )
    requested = 0
    for conn in user_conns:
        if conn.instagram_user_id and not conn.instagram_user_id.startswith("sim_"):
            if get_profile(conn.instagram_user_id):
                requested += 1
    if requested:
        messages.success(
            request,
            f"درخواست همگام‌سازی پروفایل و فالوور برای {requested} پیج ثبت شد؛ تا چند لحظه دیگر به‌روزرسانی می‌شوند.",
        )
    else:
        messages.info(request, "پیج متصلی برای همگام‌سازی یافت نشد.")
    return redirect("direct:connections")
