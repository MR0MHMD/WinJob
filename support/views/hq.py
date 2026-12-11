"""
ویوهای دفتر مرکزی مدیریت (Global HQ) و داشبورد مالی کل ۵ لاین (Support v2 — Enterprise Grade)
- نمودار خطی ۵ بازه‌ای زنده (فقط بازه‌های دارای فروش > 0)
- تسهیم کامل درآمد کل پلتفرم (ترکیب CommissionSplit + AffiliateCommission وین دایرکت)
- روند ماهانه تسهیم + تفکیک سهم هر ۵ لاین
"""
import json
from collections import defaultdict
from datetime import datetime, timedelta

import jdatetime
from django.db.models import Sum
from django.shortcuts import redirect
from django.utils import timezone
from django.views.generic import TemplateView

from accounts.models import CustomUser
from campaigns.models import Campaign, CampaignReport
from content_team.models import ContentOrder, ContentTeam
from influencers.models import Channel
from market.models import Order as MarketOrder, Product as MarketProduct
from payment.models import CommissionSplit, Invoice, Wallet, WithdrawalRequest
from product.direct.automations.models import AutomationExecution
from product.direct.connections.models import InstagramConnection
from product.direct.subscriptions.models import AffiliateCommission, UserSubscription
from product.forward.broadcast.models import BroadcastChannel, BroadcastJob
from support.mixins import BaseSupportMixin, TopManagerRequiredMixin
from tickets.models import Ticket

JALALI_MONTHS = [
    "", "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]

LINE_FINANCE_SPEC = [
    ("windirect", Invoice.Type.WINDIRECT, "وین دایرکت", "#fd5631", "bi-chat-dots-fill", "support:windirect_finance"),
    ("winforward", Invoice.Type.WINFORWARD, "وین فوروارد", "#38bdf8", "bi-rocket-takeoff-fill", "support:forward_finance"),
    ("winads", Invoice.Type.CAMPAIGN, "وین ادز", "#fdbc31", "bi-megaphone-fill", "support:ads_finance"),
    ("winmedia", Invoice.Type.CONTENT_ORDER, "وین مدیا", "#a78bfa", "bi-camera-reels-fill", "support:media_finance"),
    ("winmarket", Invoice.Type.MARKET_ORDER, "وین مارکت", "#10d396", "bi-shop-window", "support:market_finance"),
]


def _to_gregorian_dt(value):
    if value is None:
        return None
    if hasattr(value, "togregorian"):
        try:
            dt = value.togregorian()
        except Exception:
            return None
    else:
        dt = value
    if isinstance(dt, datetime):
        if timezone.is_naive(dt):
            return timezone.make_aware(dt, timezone.get_current_timezone())
        return dt
    return None


def _to_jalali_dt(value):
    if value is None:
        return None
    if isinstance(value, jdatetime.datetime):
        return value
    if isinstance(value, datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return jdatetime.datetime.fromgregorian(datetime=value)
    return None


def _compute_global_finance():
    """محاسبه کامل فروش ۵ بازه‌ای (فقط بازه‌های غیرصفر) + تفکیک ۵ لاین + تسهیم کل پلتفرم."""
    now_g = timezone.now()
    j_today = jdatetime.date.today()
    cur_ym = (j_today.year, j_today.month)
    type_to_key = {inv_type: line_key for line_key, inv_type, *_ in LINE_FINANCE_SPEC}

    all_time = {line_key: 0 for line_key, *_ in LINE_FINANCE_SPEC}
    cur_month = {line_key: 0 for line_key, *_ in LINE_FINANCE_SPEC}
    b24, b7, b30, b6m, ball = defaultdict(int), defaultdict(int), defaultdict(int), defaultdict(int), defaultdict(int)
    wallet_deposits_all = 0
    wallet_deposits_month = 0

    c24 = now_g - timedelta(hours=24)
    c7 = now_g - timedelta(days=7)
    c30 = now_g - timedelta(days=30)
    c6m = now_g - timedelta(days=185)

    paid_invoices = Invoice.objects.filter(is_paid=True).only("type", "total_amount", "payable_amount", "paid_at", "created_at")
    for inv in paid_invoices.iterator(chunk_size=500):
        amt = int(inv.total_amount or inv.payable_amount or 0)
        dt_raw = inv.paid_at or inv.created_at
        gdt = _to_gregorian_dt(dt_raw)
        jdt = _to_jalali_dt(dt_raw)
        ym = (jdt.year, jdt.month) if jdt else None

        if inv.type == Invoice.Type.WALLET:
            wallet_deposits_all += amt
            if ym == cur_ym:
                wallet_deposits_month += amt
            continue

        line_key = type_to_key.get(inv.type)
        if not line_key:
            continue
        all_time[line_key] += amt
        if ym == cur_ym:
            cur_month[line_key] += amt

        if amt > 0 and gdt and jdt:
            if gdt >= c24:
                b24[(jdt.year, jdt.month, jdt.day, jdt.hour)] += amt
            if gdt >= c7:
                b7[(jdt.year, jdt.month, jdt.day)] += amt
            if gdt >= c30:
                b30[(jdt.year, jdt.month, jdt.day)] += amt
            if gdt >= c6m:
                b6m[(jdt.year, jdt.month)] += amt
            ball[(jdt.year, jdt.month)] += amt

    def _pack(bd, fmt):
        keys = sorted(k for k, v in bd.items() if v > 0)
        vals = [bd[k] for k in keys]
        return {"labels": [fmt(k) for k in keys], "values": vals, "total": sum(vals)}

    sales_ranges = {
        "24h": _pack(b24, lambda k: f"{k[3]:02d}:00"),
        "7d": _pack(b7, lambda k: f"{k[2]} {JALALI_MONTHS[k[1]]}"),
        "30d": _pack(b30, lambda k: f"{k[2]} {JALALI_MONTHS[k[1]]}"),
        "6m": _pack(b6m, lambda k: f"{JALALI_MONTHS[k[1]]} {str(k[0])[-2:]}"),
        "all": _pack(ball, lambda k: f"{JALALI_MONTHS[k[1]]} {k[0]}"),
    }

    # تسهیم کل پلتفرم: CommissionSplit + AffiliateCommission (وین دایرکت)
    sp_all = {"ceo": 0, "dev": 0, "affiliates": 0, "managers": 0, "regional": 0, "maint": 0}
    sp_mo = {"ceo": 0, "dev": 0, "affiliates": 0, "managers": 0, "regional": 0, "maint": 0}
    sp_trend = defaultdict(lambda: {"ceo": 0, "dev": 0, "affiliates": 0, "managers": 0, "regional": 0, "maint": 0})

    for cs in CommissionSplit.objects.only(
        "ceo_amount", "developer_amount", "publish_manager_amount",
        "content_manager_amount", "regional_manager_amount", "site_maintenance_amount", "created_at"
    ).iterator(chunk_size=500):
        jdt = _to_jalali_dt(cs.created_at)
        ym = (jdt.year, jdt.month) if jdt else None
        ceo = int(cs.ceo_amount or 0)
        dev = int(cs.developer_amount or 0)
        mgr = int((cs.publish_manager_amount or 0) + (cs.content_manager_amount or 0))
        reg = int(cs.regional_manager_amount or 0)
        mnt = int(cs.site_maintenance_amount or 0)

        sp_all["ceo"] += ceo
        sp_all["dev"] += dev
        sp_all["managers"] += mgr
        sp_all["regional"] += reg
        sp_all["maint"] += mnt
        if ym == cur_ym:
            sp_mo["ceo"] += ceo
            sp_mo["dev"] += dev
            sp_mo["managers"] += mgr
            sp_mo["regional"] += reg
            sp_mo["maint"] += mnt
        if ym:
            sp_trend[ym]["ceo"] += ceo
            sp_trend[ym]["dev"] += dev
            sp_trend[ym]["managers"] += mgr
            sp_trend[ym]["regional"] += reg
            sp_trend[ym]["maint"] += mnt

    for ac in AffiliateCommission.objects.only(
        "ceo_amount", "developer_amount", "partner_amount", "marketer_amount", "server_maintenance", "created_at"
    ).iterator(chunk_size=500):
        jdt = _to_jalali_dt(ac.created_at)
        ym = (jdt.year, jdt.month) if jdt else None
        ceo = int(ac.ceo_amount or 0)
        dev = int(ac.developer_amount or 0)
        aff = int((ac.partner_amount or 0) + (ac.marketer_amount or 0))
        mnt = int(ac.server_maintenance or 0)

        sp_all["ceo"] += ceo
        sp_all["dev"] += dev
        sp_all["affiliates"] += aff
        sp_all["maint"] += mnt
        if ym == cur_ym:
            sp_mo["ceo"] += ceo
            sp_mo["dev"] += dev
            sp_mo["affiliates"] += aff
            sp_mo["maint"] += mnt
        if ym:
            sp_trend[ym]["ceo"] += ceo
            sp_trend[ym]["dev"] += dev
            sp_trend[ym]["affiliates"] += aff
            sp_trend[ym]["maint"] += mnt

    trend_keys = sorted(k for k, v in sp_trend.items() if sum(v.values()) > 0)[-6:]
    split_trend_labels = [f"{JALALI_MONTHS[k[1]]} {str(k[0])[-2:]}" for k in trend_keys]
    split_trend_datasets = [
        {"label": "مدیرعامل", "data": [sp_trend[k]["ceo"] for k in trend_keys], "backgroundColor": "#fd5631", "borderRadius": 5},
        {"label": "توسعه‌دهنده", "data": [sp_trend[k]["dev"] for k in trend_keys], "backgroundColor": "#7c5cff", "borderRadius": 5},
        {"label": "شرکا و بازاریابان", "data": [sp_trend[k]["affiliates"] for k in trend_keys], "backgroundColor": "#38bdf8", "borderRadius": 5},
        {"label": "مدیران نشر/محتوا", "data": [sp_trend[k]["managers"] for k in trend_keys], "backgroundColor": "#10d396", "borderRadius": 5},
        {"label": "مدیران استانی", "data": [sp_trend[k]["regional"] for k in trend_keys], "backgroundColor": "#ec4899", "borderRadius": 5},
        {"label": "نگهداری سیستم", "data": [sp_trend[k]["maint"] for k in trend_keys], "backgroundColor": "#fdbc31", "borderRadius": 5},
    ]

    return {
        "all_time": all_time,
        "cur_month": cur_month,
        "total_all_time": sum(all_time.values()),
        "total_cur_month": sum(cur_month.values()),
        "wallet_deposits_all": wallet_deposits_all,
        "wallet_deposits_month": wallet_deposits_month,
        "current_month_label": f"{JALALI_MONTHS[cur_ym[1]]} {cur_ym[0]}",
        "sales_ranges": sales_ranges,
        "sp_all": sp_all,
        "sp_mo": sp_mo,
        "split_trend_labels": split_trend_labels,
        "split_trend_datasets": split_trend_datasets,
    }


class HQDashboardView(BaseSupportMixin, TemplateView):
    template_name = "support/hq/dashboard.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.is_top_manager:
            from support.navigation import get_accessible_lines

            acc = get_accessible_lines(request.user)
            acc_keys = [ln["key"] for ln in acc]
            if "hq" not in acc_keys and acc:
                return redirect(acc[0]["url_name"])
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        now = timezone.now()
        week_ago = now - timedelta(days=7)

        total_users = CustomUser.objects.filter(is_active=True).count()
        new_users_7d = CustomUser.objects.filter(created_at__gte=week_ago).count()
        open_tickets_count = Ticket.objects.exclude(status="closed").count()
        total_wallets_balance = int(Wallet.objects.aggregate(s=Sum("balance"))["s"] or 0)
        pending_withdrawals_count = WithdrawalRequest.objects.filter(status="pending").count()

        wd_connected_pages = InstagramConnection.objects.filter(status=InstagramConnection.Status.CONNECTED).count()
        wd_active_subs = UserSubscription.objects.filter(ends_at__gte=now).count()
        wd_failed_24h = AutomationExecution.objects.filter(status="failed", created_at__gte=now - timedelta(days=1)).count()

        wf_active_channels = BroadcastChannel.objects.filter(is_active=True).count()
        wf_broken_channels = BroadcastChannel.objects.filter(is_active=True, bot_is_admin=False).count()
        wf_jobs_total = BroadcastJob.objects.count()

        from support.navigation import get_accessible_lines
        from support.utils import scope_support_queryset

        acc_keys = {ln["key"] for ln in get_accessible_lines(user)}
        wa_pending_campaigns = scope_support_queryset(user, Campaign.objects.filter(status="pending")).count()
        wa_pending_channels = scope_support_queryset(user, Channel.objects.filter(status="pending")).count()
        wa_pending_reports = scope_support_queryset(user, CampaignReport.objects.filter(status="pending")).count()

        wm_active_teams = ContentTeam.objects.filter(is_active=True).count()
        wm_total_orders = ContentOrder.objects.count()

        wmk_active_products = MarketProduct.objects.filter(status=MarketProduct.Status.ACTIVE).count()
        wmk_total_orders = MarketOrder.objects.count()

        rev = _compute_global_finance() if user.is_top_manager else None

        context.update({
            "is_top_manager": user.is_top_manager,
            "can_see_windirect": "windirect" in acc_keys,
            "can_see_forward": "forward" in acc_keys,
            "can_see_ads": "ads" in acc_keys,
            "can_see_media": "media" in acc_keys,
            "can_see_market": "market" in acc_keys,
            "total_users": total_users,
            "new_users_7d": new_users_7d,
            "open_tickets_count": open_tickets_count,
            "total_wallets_balance": total_wallets_balance,
            "pending_withdrawals_count": pending_withdrawals_count,
            "wd_connected_pages": wd_connected_pages,
            "wd_active_subs": wd_active_subs,
            "wd_failed_24h": wd_failed_24h,
            "wf_active_channels": wf_active_channels,
            "wf_broken_channels": wf_broken_channels,
            "wf_jobs_total": wf_jobs_total,
            "wa_pending_campaigns": wa_pending_campaigns,
            "wa_pending_channels": wa_pending_channels,
            "wa_pending_reports": wa_pending_reports,
            "wm_active_teams": wm_active_teams,
            "wm_total_orders": wm_total_orders,
            "wmk_active_products": wmk_active_products,
            "wmk_total_orders": wmk_total_orders,
            "recent_tickets": Ticket.objects.select_related("user", "title").exclude(status="closed").order_by("-created_at")[:12],
            "recent_invoices": Invoice.objects.select_related("user").filter(is_paid=True).order_by("-paid_at", "-created_at")[:15] if user.is_top_manager else [],
            "rev": rev,
            "sales_ranges_json": json.dumps(rev["sales_ranges"], ensure_ascii=False) if rev else "{}",
        })
        return context


class HQFinanceDashboardView(TopManagerRequiredMixin, TemplateView):
    template_name = "support/hq/finance.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        rev = _compute_global_finance()
        total_all = rev["total_all_time"] or 1

        line_cards = []
        for line_key, _inv_type, title, color, icon, finance_url in LINE_FINANCE_SPEC:
            amt_all = rev["all_time"][line_key]
            amt_mo = rev["cur_month"][line_key]
            share_pct = round((amt_all / total_all) * 100, 1) if rev["total_all_time"] > 0 else 0.0
            line_cards.append({
                "key": line_key,
                "title": title,
                "color": color,
                "icon": icon,
                "finance_url": finance_url,
                "all_time": amt_all,
                "cur_month": amt_mo,
                "share_pct": share_pct,
            })

        total_wallets_balance = int(Wallet.objects.aggregate(s=Sum("balance"))["s"] or 0)
        pending_withdrawals = WithdrawalRequest.objects.filter(status="pending")
        completed_withdrawals = WithdrawalRequest.objects.filter(status="completed")

        context.update({
            "rev": rev,
            "line_cards": line_cards,
            "total_wallets_balance": total_wallets_balance,
            "pending_withdrawals_count": pending_withdrawals.count(),
            "pending_withdrawals_sum": int(pending_withdrawals.aggregate(s=Sum("amount"))["s"] or 0),
            "completed_withdrawals_sum": int(completed_withdrawals.aggregate(s=Sum("amount"))["s"] or 0),
            "recent_paid_invoices": Invoice.objects.select_related("user").filter(is_paid=True).order_by("-paid_at", "-created_at")[:35],
            "sales_ranges_json": json.dumps(rev["sales_ranges"], ensure_ascii=False),
            "split_trend_labels_json": json.dumps(rev["split_trend_labels"], ensure_ascii=False),
            "split_trend_datasets_json": json.dumps(rev["split_trend_datasets"], ensure_ascii=False),
        })
        return context
