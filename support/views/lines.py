"""
ویوهای داشبورد، مالی اختصاصی و مانیتورینگ لاین‌های وین ادز، وین مدیا و وین مارکت (Support v2 — Phase 4)
"""
import json
from collections import defaultdict
from datetime import datetime, timedelta

import jdatetime
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.generic import TemplateView

from campaigns.models import Campaign, CampaignReport
from content_team.models import ContentOrder, ContentTeam
from influencers.models import Channel
from market.models import (
    GuestOrder,
    Order as MarketOrder,
    Product as MarketProduct,
    SupplierProfile,
    SupportOrderRequest,
)
from payment.models import CommissionSplit, Invoice
from support.mixins import (
    ContentManagerRequiredMixin,
    LineFinanceMixin,
    PublishManagerRequiredMixin,
    TopManagerRequiredMixin,
)

JALALI_MONTHS = [
    "", "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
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


def _build_invoice_line_finance(invoice_type: str):
    """محاسبه دقیق فروش ۵ بازه‌ای (فقط بازه‌های دارای فروش > 0) + تسهیم CommissionSplit برای یک لاین."""
    now_g = timezone.now()
    j_today = jdatetime.date.today()
    cur_ym = (j_today.year, j_today.month)

    paid_invoices = list(
        Invoice.objects.select_related("user")
        .filter(type=invoice_type, is_paid=True)
        .order_by("created_at")
    )

    b24, b7, b30, b6m, ball = defaultdict(int), defaultdict(int), defaultdict(int), defaultdict(int), defaultdict(int)
    total_all = 0
    total_month = 0

    c24 = now_g - timedelta(hours=24)
    c7 = now_g - timedelta(days=7)
    c30 = now_g - timedelta(days=30)
    c6m = now_g - timedelta(days=185)

    for inv in paid_invoices:
        amt = int(inv.total_amount or inv.payable_amount or 0)
        total_all += amt
        dt_raw = inv.paid_at or inv.created_at
        gdt = _to_gregorian_dt(dt_raw)
        jdt = _to_jalali_dt(dt_raw)
        if not gdt or not jdt:
            continue
        if (jdt.year, jdt.month) == cur_ym:
            total_month += amt
        if amt > 0:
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

    split_qs = list(
        CommissionSplit.objects.select_related("invoice__user")
        .filter(invoice__type=invoice_type)
        .order_by("-created_at")
    )
    split_all = {"ceo": 0, "dev": 0, "pub": 0, "cnt": 0, "reg": 0, "maint": 0}
    split_month = {"ceo": 0, "dev": 0, "pub": 0, "cnt": 0, "reg": 0, "maint": 0}
    sp_trend = defaultdict(lambda: {"ceo": 0, "dev": 0, "pub": 0, "cnt": 0, "reg": 0, "maint": 0})

    for sp in split_qs:
        jdt = _to_jalali_dt(sp.created_at)
        ym = (jdt.year, jdt.month) if jdt else None
        vals = {
            "ceo": int(sp.ceo_amount or 0),
            "dev": int(sp.developer_amount or 0),
            "pub": int(sp.publish_manager_amount or 0),
            "cnt": int(sp.content_manager_amount or 0),
            "reg": int(sp.regional_manager_amount or 0),
            "maint": int(sp.site_maintenance_amount or 0),
        }
        for k, v in vals.items():
            split_all[k] += v
            if ym == cur_ym:
                split_month[k] += v
            if ym:
                sp_trend[ym][k] += v

    trend_keys = sorted(k for k, v in sp_trend.items() if sum(v.values()) > 0)[-6:]
    split_trend_labels = [f"{JALALI_MONTHS[k[1]]} {str(k[0])[-2:]}" for k in trend_keys]
    split_trend_datasets = [
        {"label": "مدیرعامل", "data": [sp_trend[k]["ceo"] for k in trend_keys], "backgroundColor": "#fd5631", "borderRadius": 5},
        {"label": "توسعه‌دهنده", "data": [sp_trend[k]["dev"] for k in trend_keys], "backgroundColor": "#7c5cff", "borderRadius": 5},
        {"label": "مدیر نشر", "data": [sp_trend[k]["pub"] for k in trend_keys], "backgroundColor": "#38bdf8", "borderRadius": 5},
        {"label": "مدیر محتوا", "data": [sp_trend[k]["cnt"] for k in trend_keys], "backgroundColor": "#10d396", "borderRadius": 5},
        {"label": "مدیر استانی", "data": [sp_trend[k]["reg"] for k in trend_keys], "backgroundColor": "#ec4899", "borderRadius": 5},
        {"label": "نگهداری سیستم", "data": [sp_trend[k]["maint"] for k in trend_keys], "backgroundColor": "#fdbc31", "borderRadius": 5},
    ]

    count = len(paid_invoices)
    aov = int(total_all / count) if count else 0

    return {
        "current_month_label": f"{JALALI_MONTHS[cur_ym[1]]} {cur_ym[0]}",
        "total_all": total_all,
        "total_month": total_month,
        "invoices_count": count,
        "aov": aov,
        "split_totals": split_all,
        "split_month": split_month,
        "splits_ledger": split_qs[:60],
        "recent_invoices": list(reversed(paid_invoices[-60:])),
        "sales_ranges_json": json.dumps(sales_ranges, ensure_ascii=False),
        "split_trend_labels_json": json.dumps(split_trend_labels, ensure_ascii=False),
        "split_trend_datasets_json": json.dumps(split_trend_datasets, ensure_ascii=False),
    }


# ==============================================================================
# 1. لاین وین ادز (WinAds) — داشبورد و مالی اختصاصی
# ==============================================================================
class AdsSupportDashboardView(PublishManagerRequiredMixin, TemplateView):
    template_name = "support/lines/ads_dashboard.html"

    def get_context_data(self, **kwargs):
        from accounts.models import CustomUser
        from core.models import Platform
        from influencers.models import ChannelBooking
        from support.utils import scope_support_queryset

        context = super().get_context_data(**kwargs)
        user = self.request.user

        camps_qs = scope_support_queryset(user, Campaign.objects.all())
        chans_qs = scope_support_queryset(user, Channel.objects.all())
        reps_qs = scope_support_queryset(user, CampaignReport.objects.all())
        books_qs = scope_support_queryset(user, ChannelBooking.objects.all())
        plats_qs = scope_support_queryset(user, Platform.objects.filter(is_active=True)).order_by("id")

        if user.is_regional_manager and user.province_id:
            camps_qs = camps_qs.filter(advertiser__user__province=user.province)
            chans_qs = chans_qs.filter(province=user.province)
            books_qs = books_qs.filter(channel__province=user.province)

        # کارت‌های وضعیت ۶ پلتفرم در اسکوپ مدیر فعلی
        platform_cards = []
        for plat in plats_qs:
            p_chans = chans_qs.filter(platform=plat)
            p_camps = camps_qs.filter(platform=plat)
            p_reps = reps_qs.filter(campaign_influencer__campaign__platform=plat, status="pending")
            platform_cards.append({
                "platform": plat,
                "approved_channels": p_chans.filter(status="approved", is_active=True).count(),
                "pending_channels": p_chans.filter(status="pending").count(),
                "total_campaigns": p_camps.count(),
                "pending_campaigns": p_camps.filter(status="pending").count(),
                "pending_reports": p_reps.count(),
            })

        # تفکیک کاربران فعال وین ادز (تبلیغ‌دهنده، ناشر، هر دو)
        if user.is_top_manager:
            wa_users_qs = CustomUser.objects.filter(
                Q(advertiser_profile__isnull=False) | Q(influencer_profile__isnull=False)
            )
        else:
            wa_users_qs = scope_support_queryset(user, CustomUser.objects.all())
            if user.is_regional_manager and user.province_id:
                wa_users_qs = wa_users_qs.filter(province=user.province)

        wa_adv_only = wa_users_qs.filter(advertiser_profile__isnull=False, influencer_profile__isnull=True).count()
        wa_inf_only = wa_users_qs.filter(influencer_profile__isnull=False, advertiser_profile__isnull=True).count()
        wa_both = wa_users_qs.filter(advertiser_profile__isnull=False, influencer_profile__isnull=False).count()

        context.update({
            "is_top_manager": user.is_top_manager,
            "total_campaigns": camps_qs.count(),
            "pending_campaigns": camps_qs.filter(status="pending").count(),
            "active_channels": chans_qs.filter(status="approved", is_active=True).count(),
            "pending_channels": chans_qs.filter(status="pending").count(),
            "pending_reports": reps_qs.filter(status="pending").count(),
            "open_bookings": books_qs.filter(status="pending").count(),
            "platform_cards": platform_cards,
            "wa_adv_only": wa_adv_only,
            "wa_inf_only": wa_inf_only,
            "wa_both": wa_both,
            "wa_total_users": wa_adv_only + wa_inf_only + wa_both,
            "recent_campaigns": list(camps_qs.select_related("advertiser__user", "platform").order_by("-created_at")[:15]),
            "recent_channels": list(chans_qs.select_related("influencer__user", "platform").filter(status="pending").order_by("-created_at")[:12]),
            "recent_reports": list(reps_qs.select_related("campaign_influencer__campaign__platform", "campaign_influencer__channel").filter(status="pending").order_by("-created_at")[:12]),
        })
        return context


class AdsFinanceDashboardView(LineFinanceMixin, TemplateView):
    template_name = "support/lines/line_finance.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(_build_invoice_line_finance(Invoice.Type.CAMPAIGN))
        context.update({
            "line_title": "وین ادز (تبلیغات و ناشران)",
            "line_icon": "bi-megaphone-fill",
            "back_url_name": "support:ads_dashboard",
            "show_pub_share": True,
            "show_cnt_share": False,
        })
        return context


# ==============================================================================
# 2. لاین وین مدیا (WinMedia) — داشبورد و مالی اختصاصی
# ==============================================================================
class MediaSupportDashboardView(ContentManagerRequiredMixin, TemplateView):
    template_name = "support/lines/media_dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "is_top_manager": self.request.user.is_top_manager,
            "total_teams": ContentTeam.objects.count(),
            "active_teams": ContentTeam.objects.filter(is_active=True).count(),
            "total_orders": ContentOrder.objects.count(),
            "completed_orders": ContentOrder.objects.filter(status=ContentOrder.Status.COMPLETED).count(),
            "recent_orders": list(ContentOrder.objects.select_related("team", "campaign").order_by("-created_at")[:15]),
            "top_teams": list(ContentTeam.objects.filter(is_active=True).annotate(orders_cnt=Count("orders")).order_by("-orders_cnt")[:10]),
        })
        return context


class MediaFinanceDashboardView(LineFinanceMixin, TemplateView):
    template_name = "support/lines/line_finance.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(_build_invoice_line_finance(Invoice.Type.CONTENT_ORDER))
        context.update({
            "line_title": "وین مدیا (تولید محتوا)",
            "line_icon": "bi-camera-reels-fill",
            "back_url_name": "support:media_dashboard",
            "show_pub_share": False,
            "show_cnt_share": True,
        })
        return context


# ==============================================================================
# 3. لاین وین مارکت (WinMarket) — داشبورد، سفارش‌ها، جزئیات سفارش، محصولات و مالی
# ==============================================================================
class MarketSupportDashboardView(TopManagerRequiredMixin, TemplateView):
    template_name = "support/market/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "total_products": MarketProduct.objects.count(),
            "active_products": MarketProduct.objects.filter(status=MarketProduct.Status.ACTIVE).count(),
            "suppliers_count": SupplierProfile.objects.filter(is_active=True).count(),
            "total_orders": MarketOrder.objects.count(),
            "guest_orders_count": GuestOrder.objects.count(),
            "support_requests_count": SupportOrderRequest.objects.filter(status="pending").count(),
            "recent_orders": list(MarketOrder.objects.select_related("user").order_by("-created_at")[:15]),
            "recent_guest_orders": list(GuestOrder.objects.order_by("-created_at")[:10]),
        })
        return context


class MarketOrderListView(TopManagerRequiredMixin, TemplateView):
    template_name = "support/market/orders.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        status_f = (self.request.GET.get("status") or "").strip()

        qs = MarketOrder.objects.select_related("user").order_by("-created_at")
        if q:
            qs = qs.filter(Q(user__phone_number__icontains=q) | Q(user__nickname__icontains=q))
        if status_f:
            qs = qs.filter(status=status_f)

        context.update({
            "orders": list(qs[:120]),
            "total_count": qs.count(),
            "status_choices": MarketOrder.Status.choices,
            "q": q,
            "status_f": status_f,
        })
        return context


class MarketOrderDetailView(TopManagerRequiredMixin, TemplateView):
    template_name = "support/market/order_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        order = get_object_or_404(MarketOrder.objects.select_related("user").prefetch_related("items__supplier"), pk=kwargs["pk"])
        context.update({
            "order": order,
            "items": list(order.items.all()),
        })
        return context


class MarketProductListView(TopManagerRequiredMixin, TemplateView):
    template_name = "support/market/products.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        status_f = (self.request.GET.get("status") or "").strip()

        qs = MarketProduct.objects.select_related("supplier__user").order_by("-created_at")
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(supplier__brand_name__icontains=q))
        if status_f:
            qs = qs.filter(status=status_f)

        context.update({
            "products": list(qs[:120]),
            "total_count": qs.count(),
            "status_choices": MarketProduct.Status.choices,
            "q": q,
            "status_f": status_f,
        })
        return context


class MarketFinanceDashboardView(LineFinanceMixin, TemplateView):
    template_name = "support/lines/line_finance.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(_build_invoice_line_finance(Invoice.Type.MARKET_ORDER))
        context.update({
            "line_title": "وین مارکت (فروشگاه آنلاین)",
            "line_icon": "bi-shop-window",
            "back_url_name": "support:market_dashboard",
            "show_pub_share": False,
            "show_cnt_share": False,
        })
        return context
