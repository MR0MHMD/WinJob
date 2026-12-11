"""داشبورد یکپارچه وین دایرکت (هم‌الگو با داشبورد وین‌فوروارد در تم اینستاگرامی) + API نمودار خطی AJAX."""

from __future__ import annotations

import json
from datetime import timedelta
from zoneinfo import ZoneInfo

import jdatetime
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from product.direct.common.cache_store import clear_page_meta_alert
from product.direct.common.context import get_user_meta_alerts
from product.direct.common.safety import get_safety_guide_url

from product.direct.automations.models import (
    Automation,
    AutomationExecution,
    IncomingDirectMessage,
)
from product.direct.connections.models import InstagramConnection
from product.direct.tools.models import ConversationForm
from product.direct.tools.models import Showcase
from product.direct.subscriptions.services import as_datetime, current_period

_TEHRAN_TZ = ZoneInfo("Asia/Tehran")
_WEEKDAYS_FA = ("شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنج‌شنبه", "جمعه")
_MONTHS_FA = (
    "",
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)


def _persian_today_str() -> str:
    today = jdatetime.date.today()
    return f"{_WEEKDAYS_FA[today.weekday()]} {today.day} {_MONTHS_FA[today.month]} {today.year}"


def _to_gregorian_dt(value):
    if value is None:
        return None
    dt = as_datetime(value)
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _format_jalali_short(value) -> str:
    dt = _to_gregorian_dt(value)
    if not dt:
        return "—"
    jdt = jdatetime.datetime.fromgregorian(datetime=dt.astimezone(_TEHRAN_TZ))
    return jdt.strftime("%Y/%m/%d · %H:%M")


def _build_chart_series(user, range_key: str = "7d") -> dict:
    """داده‌های نمودار خطی ۳گانه (پست، استوری، دایرکت) برای بازه‌های 24h / 7d / 14d / 30d."""
    if range_key not in ("24h", "7d", "14d", "30d"):
        range_key = "7d"

    now = timezone.now()
    now_local = now.astimezone(_TEHRAN_TZ)

    comment_base = AutomationExecution.objects.filter(automation__connection__owner=user)
    dm_base = IncomingDirectMessage.objects.filter(connection__owner=user)

    if range_key == "24h":
        cutoff = now - timedelta(hours=24)
        base_hour = now_local.replace(minute=0, second=0, microsecond=0)
        slots = [base_hour - timedelta(hours=i) for i in range(23, -1, -1)]
        slot_index = {(s.date(), s.hour): idx for idx, s in enumerate(slots)}
        labels = [s.strftime("%H:00") for s in slots]
        post_s = [0] * 24
        story_s = [0] * 24
        direct_s = [0] * 24
        ok_count = 0
        total_in_range = 0

        for created_at, st in comment_base.values_list("created_at", "status"):
            dt = _to_gregorian_dt(created_at)
            if dt and dt >= cutoff:
                ldt = dt.astimezone(_TEHRAN_TZ)
                idx = slot_index.get((ldt.date(), ldt.hour))
                if idx is not None:
                    post_s[idx] += 1
                    total_in_range += 1
                    if st != AutomationExecution.Status.FAILED:
                        ok_count += 1

        for created_at, resp in dm_base.values_list("created_at", "response"):
            dt = _to_gregorian_dt(created_at)
            if dt and dt >= cutoff:
                ldt = dt.astimezone(_TEHRAN_TZ)
                idx = slot_index.get((ldt.date(), ldt.hour))
                if idx is not None:
                    r = resp or {}
                    if r.get("trigger") == "story_reply":
                        story_s[idx] += 1
                    else:
                        direct_s[idx] += 1
                    total_in_range += 1
                    if r.get("ok", True):
                        ok_count += 1
    else:
        days = {"7d": 7, "14d": 14, "30d": 30}[range_key]
        cutoff = now - timedelta(days=days)
        today_g = now_local.date()
        day_keys = [today_g - timedelta(days=i) for i in range(days - 1, -1, -1)]
        day_index = {d: idx for idx, d in enumerate(day_keys)}
        labels = []
        for d in day_keys:
            jd = jdatetime.date.fromgregorian(date=d)
            labels.append(f"{jd.day} {_MONTHS_FA[jd.month]}")
        post_s = [0] * days
        story_s = [0] * days
        direct_s = [0] * days
        ok_count = 0
        total_in_range = 0

        for created_at, st in comment_base.values_list("created_at", "status"):
            dt = _to_gregorian_dt(created_at)
            if dt and dt >= cutoff:
                d = dt.astimezone(_TEHRAN_TZ).date()
                idx = day_index.get(d)
                if idx is not None:
                    post_s[idx] += 1
                    total_in_range += 1
                    if st != AutomationExecution.Status.FAILED:
                        ok_count += 1

        for created_at, resp in dm_base.values_list("created_at", "response"):
            dt = _to_gregorian_dt(created_at)
            if dt and dt >= cutoff:
                d = dt.astimezone(_TEHRAN_TZ).date()
                idx = day_index.get(d)
                if idx is not None:
                    r = resp or {}
                    if r.get("trigger") == "story_reply":
                        story_s[idx] += 1
                    else:
                        direct_s[idx] += 1
                    total_in_range += 1
                    if r.get("ok", True):
                        ok_count += 1

    totals = [post_s[i] + story_s[i] + direct_s[i] for i in range(len(labels))]
    peak_val = max(totals) if totals else 0
    peak_label = labels[totals.index(peak_val)] if peak_val > 0 else "—"

    return {
        "range": range_key,
        "labels": labels,
        "post": post_s,
        "story": story_s,
        "direct": direct_s,
        "summary": {
            "total": total_in_range,
            "post_total": sum(post_s),
            "story_total": sum(story_s),
            "direct_total": sum(direct_s),
            "success_rate": round((ok_count / total_in_range) * 100) if total_in_range else 100,
            "peak_label": peak_label,
            "peak_val": peak_val,
        },
    }


@login_required(login_url="accounts:login")
@require_GET
def dashboard_chart_api(request):
    """اندپوینت AJAX نمودار خطی داشبورد برای بازه‌های 24h / 7d / 14d / 30d."""
    range_key = request.GET.get("range", "7d").strip()
    return JsonResponse(_build_chart_series(request.user, range_key))


@login_required(login_url="accounts:login")
def dashboard(request):
    """داشبورد فرماندهی وین دایرکت با آمار زنده، نمودار خطی AJAX و نمای کامل پیج‌ها و اجراها."""
    user = request.user
    now = timezone.now()

    # ==================== اشتراک فعال ====================
    subscription = current_period(user)
    subscription_days_left = 0
    subscription_progress_pct = 0
    allowed_pages = 0
    if subscription:
        allowed_pages = int((subscription.capabilities or {}).get("max_pages", 1))
        ends_dt = _to_gregorian_dt(subscription.ends_at)
        if ends_dt:
            subscription_days_left = max((ends_dt - now).days, 0)
        total_days = max(int(subscription.duration_days or 1), 1)
        subscription_progress_pct = min(100, max(0, round((subscription_days_left / total_days) * 100)))

    # ==================== پیج‌های واقعی (بدون حساب آزمایشی) ====================
    connections = list(
        InstagramConnection.objects.filter(owner=user)
        .exclude(status=InstagramConnection.Status.SIMULATED)
        .annotate(rules_count=Count("automations", distinct=True))
        .order_by("-created_at")
    )
    connected_pages_count = sum(
        1 for c in connections if c.status == InstagramConnection.Status.CONNECTED
    )
    expiring_pages_count = sum(
        1 for c in connections if c.token_status in ("expiring", "expired")
    )

    # ==================== قوانین، ویترین‌ها و فرم‌ها ====================
    rule_stats = Automation.objects.filter(connection__owner=user).aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        post=Count("id", filter=Q(target_type=Automation.TargetType.POST)),
        story=Count("id", filter=Q(target_type=Automation.TargetType.STORY)),
        direct=Count("id", filter=Q(target_type=Automation.TargetType.DIRECT)),
    )
    showcases_count = Showcase.objects.filter(connection__owner=user).count()
    forms_count = ConversationForm.objects.filter(connection__owner=user).count()

    # ==================== آمار یکپارچه اجراها ====================
    comment_execs_base = AutomationExecution.objects.filter(automation__connection__owner=user)
    dm_events_base = IncomingDirectMessage.objects.filter(connection__owner=user)

    comment_agg = comment_execs_base.aggregate(
        total=Count("id"),
        sent=Count("id", filter=Q(status=AutomationExecution.Status.SENT)),
        pending=Count("id", filter=Q(status=AutomationExecution.Status.FOLLOW_REQUIRED)),
        failed=Count("id", filter=Q(status=AutomationExecution.Status.FAILED)),
    )
    dm_responses = list(dm_events_base.values_list("response", flat=True))
    dm_total = len(dm_responses)
    dm_sent = sum(1 for resp in dm_responses if (resp or {}).get("ok", True))
    dm_failed = dm_total - dm_sent

    total_executions = (comment_agg["total"] or 0) + dm_total
    sent_executions = (comment_agg["sent"] or 0) + dm_sent
    pending_executions = comment_agg["pending"] or 0
    failed_executions = (comment_agg["failed"] or 0) + dm_failed
    success_rate = round((sent_executions / total_executions) * 100) if total_executions else 100

    # ==================== نمودار خطی اولیه (۷ روز اخیر) ====================
    initial_chart = _build_chart_series(user, "7d")

    # ==================== ۸ فعالیت اخیر یکپارچه ====================
    recent_items = []
    for ex in comment_execs_base.select_related(
        "automation", "automation__connection", "event"
    ).order_by("-created_at")[:8]:
        dt = _to_gregorian_dt(ex.created_at)
        recent_items.append(
            {
                "ts": dt.timestamp() if dt else 0,
                "trigger": "post",
                "trigger_label": "کامنت پست",
                "trigger_icon": "grid-1x2-fill",
                "page_username": ex.automation.connection.username,
                "rule_name": ex.automation.name,
                "customer": ex.event.customer_username or ex.event.customer_id or "کاربر اینستاگرام",
                "text": (ex.event.text or "")[:85],
                "status": ex.status,
                "status_label": ex.get_status_display(),
                "time_str": _format_jalali_short(ex.created_at),
            }
        )

    for ev in dm_events_base.select_related("connection").order_by("-created_at")[:8]:
        dt = _to_gregorian_dt(ev.created_at)
        resp = ev.response or {}
        is_story = resp.get("trigger") == "story_reply"
        ok = bool(resp.get("ok", True))
        recent_items.append(
            {
                "ts": dt.timestamp() if dt else 0,
                "trigger": "story" if is_story else "direct",
                "trigger_label": "ریپلای استوری" if is_story else "پیام دایرکت",
                "trigger_icon": "play-circle-fill" if is_story else "chat-dots-fill",
                "page_username": ev.connection.username,
                "rule_name": resp.get("automation_name") or "پاسخ هوشمند",
                "customer": ev.sender_id or "کاربر اینستاگرام",
                "text": (ev.text or "")[:85],
                "status": "sent" if ok else "failed",
                "status_label": "ارسال شده" if ok else "ناموفق",
                "time_str": _format_jalali_short(ev.created_at),
            }
        )

    recent_items.sort(key=lambda item: item["ts"], reverse=True)
    recent_activities = recent_items[:8]

    context = {
        "noindex": True,
        "safety_guide_url": get_safety_guide_url(),
        "page_meta_alerts": get_user_meta_alerts(user),
        "persian_date": _persian_today_str(),
        "subscription": subscription,
        "subscription_days_left": subscription_days_left,
        "subscription_progress_pct": subscription_progress_pct,
        "allowed_pages": allowed_pages,
        "connections": connections[:6],
        "total_pages_count": len(connections),
        "connected_pages_count": connected_pages_count,
        "expiring_pages_count": expiring_pages_count,
        "total_rules_count": rule_stats["total"] or 0,
        "active_rules_count": rule_stats["active"] or 0,
        "post_rules_count": rule_stats["post"] or 0,
        "story_rules_count": rule_stats["story"] or 0,
        "direct_rules_count": rule_stats["direct"] or 0,
        "showcases_count": showcases_count,
        "forms_count": forms_count,
        "total_executions": total_executions,
        "sent_executions": sent_executions,
        "pending_executions": pending_executions,
        "failed_executions": failed_executions,
        "success_rate": success_rate,
        "initial_chart_json": json.dumps(initial_chart, ensure_ascii=False),
        "recent_activities": recent_activities,
    }
    return render(request, "product/direct/common/dashboard.html", context)


@login_required(login_url="accounts:login")
@require_POST
def dismiss_meta_alert(request, connection_id: int):
    """بستن دستی هشدار متا روی پیج پس از بررسی Support Inbox توسط کاربر."""
    conn = get_object_or_404(InstagramConnection, pk=connection_id, owner=request.user)
    if conn.instagram_user_id:
        clear_page_meta_alert(conn.instagram_user_id)
    messages.info(request, f"هشدار متا برای پیج @{conn.username} بسته شد.")
    next_url = (request.POST.get("next") or "").strip()
    if next_url.startswith("/"):
        return redirect(next_url)
    return redirect("direct:dashboard")