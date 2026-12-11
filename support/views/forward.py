"""
پنل مانیتورینگ و مدیریت مالی اختصاصی لاین وین فوروارد (Support v2 — Phase 3)
- صفر اکشن تغییر دستی/شارژ توکن (امنیت کامل)
- آماده اتصال به شریک تجاری وین فوروارد (ForwardMonitoringMixin)؛ بخش مالی اکیداً فقط CEO/Developer (LineFinanceMixin).
- صفر هشدار naive datetime (استفاده از timezone.now()).
"""
import json
from collections import defaultdict
from datetime import datetime, timedelta

import jdatetime
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.generic import TemplateView

from accounts.models import CustomUser
from core.models import Platform
from payment.models import CommissionSplit, Invoice
from product.forward.broadcast.models import (
    BroadcastChannel,
    BroadcastHub,
    BroadcastJob,
    BroadcastTarget,
    ChannelPreset,
)
from product.forward.messengers.models import BotUser
from product.forward.subscriptions.models import (
    ForwardAffiliateCommission,
    ForwardCoupon,
    ForwardReferralCode,
    ForwardSubscriptionAccount,
    ForwardSubscriptionOrder,
    ForwardSubscriptionPlan,
    ForwardTokenTransaction,
)
from support.mixins import ForwardMonitoringMixin, LineFinanceMixin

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


# ==============================================================================
# 1. داشبورد فرماندهی مانیتورینگ وین فوروارد (/support/forward/)
# ==============================================================================
class ForwardSupportDashboardView(ForwardMonitoringMixin, TemplateView):
    template_name = "support/forward/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()
        cutoff_24h = now - timedelta(days=1)
        cutoff_14d = now - timedelta(days=14)

        active_channels = BroadcastChannel.objects.filter(is_active=True)
        total_channels = active_channels.count()
        broken_channels = list(
            active_channels.select_related("user", "platform")
            .filter(bot_is_admin=False)
            .order_by("-pk")[:12]
        )

        total_hubs = BroadcastHub.objects.filter(is_active=True).count()
        total_presets = ChannelPreset.objects.filter(is_active=True).count()
        total_bot_users = BotUser.objects.count()
        total_tokens_circulating = int(
            ForwardSubscriptionAccount.objects.aggregate(s=Sum("token_balance"))["s"] or 0
        )

        # سلامت ارسال ۲۴ ساعت اخیر
        targets_24h = BroadcastTarget.objects.filter(job__created_at__gte=cutoff_24h)
        succ_24h = targets_24h.filter(status=BroadcastTarget.Status.SUCCESS).count()
        fail_24h = targets_24h.filter(status=BroadcastTarget.Status.FAILED).count()
        total_24h = targets_24h.count()
        success_rate_24h = round((succ_24h / total_24h) * 100, 1) if total_24h > 0 else 100.0

        # کارت سلامت ۵ پیام‌رسان
        platform_health = []
        for plat in Platform.objects.filter(is_active=True).order_by("id"):
            ch_qs = BroadcastChannel.objects.filter(platform=plat, is_active=True)
            ch_cnt = ch_qs.count()
            t_qs = BroadcastTarget.objects.filter(channel__platform=plat)
            t_total = t_qs.count()
            t_ok = t_qs.filter(status=BroadcastTarget.Status.SUCCESS).count()
            if ch_cnt > 0 or t_total > 0 or plat.slug in ("telegram", "eitaa", "bale", "rubika", "soroush"):
                platform_health.append({
                    "platform": plat,
                    "channels_count": ch_cnt,
                    "broken_count": ch_qs.filter(bot_is_admin=False).count(),
                    "deliveries_total": t_total,
                    "success_rate": round((t_ok / t_total) * 100, 1) if t_total > 0 else 100.0,
                })

        # نمودار ۱۴ روز اخیر (فقط روزهای دارای ارسال!)
        daily_ok = defaultdict(int)
        daily_fail = defaultdict(int)
        for job in BroadcastJob.objects.filter(created_at__gte=cutoff_14d).only("success_count", "failed_count", "created_at").iterator(chunk_size=400):
            jdt = _to_jalali_dt(job.created_at)
            if not jdt:
                continue
            dk = (jdt.year, jdt.month, jdt.day)
            daily_ok[dk] += int(job.success_count or 0)
            daily_fail[dk] += int(job.failed_count or 0)

        active_days = sorted(k for k in (set(daily_ok) | set(daily_fail)) if (daily_ok[k] + daily_fail[k]) > 0)
        chart_labels = [f"{d[2]} {JALALI_MONTHS[d[1]]}" for d in active_days]
        chart_datasets = [
            {"label": "تحویل موفق", "data": [daily_ok[d] for d in active_days], "borderColor": "#10d396", "backgroundColor": "rgba(16,211,150,0.18)", "fill": True, "tension": 0.35},
            {"label": "تحویل ناموفق", "data": [daily_fail[d] for d in active_days], "borderColor": "#fd5631", "backgroundColor": "rgba(253,86,49,0.18)", "fill": True, "tension": 0.35},
        ]

        recent_problem_jobs = list(
            BroadcastJob.objects.select_related("message__user")
            .filter(status__in=[BroadcastJob.Status.FAILED, BroadcastJob.Status.PARTIAL])
            .order_by("-created_at")[:10]
        )

        context.update({
            "is_top_manager": self.request.user.is_top_manager,
            "total_channels": total_channels,
            "broken_channels": broken_channels,
            "total_hubs": total_hubs,
            "total_presets": total_presets,
            "total_bot_users": total_bot_users,
            "total_tokens_circulating": total_tokens_circulating,
            "succ_24h": succ_24h,
            "fail_24h": fail_24h,
            "success_rate_24h": success_rate_24h,
            "platform_health": platform_health,
            "recent_problem_jobs": recent_problem_jobs,
            "chart_labels_json": json.dumps(chart_labels, ensure_ascii=False),
            "chart_datasets_json": json.dumps(chart_datasets, ensure_ascii=False),
        })
        return context


# ==============================================================================
# 2. لیست جاب‌ها + صفحه جزئیات هر جاب (/support/forward/jobs/ و /jobs/<pk>/)
# ==============================================================================
class ForwardJobListView(ForwardMonitoringMixin, TemplateView):
    template_name = "support/forward/jobs.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        status_f = (self.request.GET.get("status") or "").strip()

        qs = BroadcastJob.objects.select_related("message__user").order_by("-created_at")
        if q:
            qs = qs.filter(
                Q(message__user__phone_number__icontains=q)
                | Q(message__user__nickname__icontains=q)
                | Q(public_slug__icontains=q)
            )
        if status_f:
            qs = qs.filter(status=status_f)

        context.update({
            "jobs": list(qs[:120]),
            "total_count": qs.count(),
            "q": q,
            "status_f": status_f,
            "status_choices": BroadcastJob.Status.choices,
        })
        return context


class ForwardJobDetailView(ForwardMonitoringMixin, TemplateView):
    template_name = "support/forward/job_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        job = get_object_or_404(BroadcastJob.objects.select_related("message__user"), pk=kwargs["pk"])
        targets = list(
            job.targets.select_related("channel__platform", "channel__user").order_by("status", "pk")
        )
        context.update({
            "job": job,
            "targets": targets,
        })
        return context


# ==============================================================================
# 3. لیست کانال‌ها + صفحه جزئیات کانال (/support/forward/channels/ و /channels/<pk>/)
# ==============================================================================
class ForwardChannelListView(ForwardMonitoringMixin, TemplateView):
    template_name = "support/forward/channels.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        plat_f = (self.request.GET.get("platform") or "").strip()
        admin_f = (self.request.GET.get("admin") or "").strip()

        qs = BroadcastChannel.objects.select_related("user", "platform").annotate(
            deliveries_count=Count("broadcast_targets")
        ).order_by("-pk")

        if q:
            qs = qs.filter(
                Q(title__icontains=q)
                | Q(username__icontains=q)
                | Q(chat_id__icontains=q)
                | Q(user__phone_number__icontains=q)
            )
        if plat_f:
            qs = qs.filter(platform__slug=plat_f)
        if admin_f == "yes":
            qs = qs.filter(bot_is_admin=True)
        elif admin_f == "no":
            qs = qs.filter(bot_is_admin=False)

        context.update({
            "channels": list(qs[:120]),
            "total_count": qs.count(),
            "platforms": Platform.objects.filter(is_active=True).order_by("name"),
            "q": q,
            "plat_f": plat_f,
            "admin_f": admin_f,
        })
        return context


class ForwardChannelDetailView(ForwardMonitoringMixin, TemplateView):
    template_name = "support/forward/channel_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        channel = get_object_or_404(BroadcastChannel.objects.select_related("user", "platform"), pk=kwargs["pk"])
        recent_targets = list(
            channel.broadcast_targets.select_related("job__message").order_by("-pk")[:30]
        )
        hubs = list(channel.broadcast_hubs.select_related("platform").all()) if hasattr(channel, "broadcast_hubs") else []
        context.update({
            "channel": channel,
            "recent_targets": recent_targets,
            "hubs": hubs,
        })
        return context


# ==============================================================================
# 4. صفحه مستقل هاب‌های تیمی و قالب‌های امضا (/support/forward/hubs/)
# ==============================================================================
class ForwardHubsListView(ForwardMonitoringMixin, TemplateView):
    template_name = "support/forward/hubs.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()

        hubs_qs = BroadcastHub.objects.select_related("user", "platform", "preset").annotate(
            channels_count=Count("channels", distinct=True)
        ).order_by("-pk")
        if q:
            hubs_qs = hubs_qs.filter(
                Q(title__icontains=q) | Q(user__phone_number__icontains=q) | Q(user__nickname__icontains=q)
            )

        presets = list(
            ChannelPreset.objects.select_related("user").annotate(
                channels_count=Count("channels", distinct=True)
            ).order_by("-pk")[:60]
        )

        context.update({
            "hubs": list(hubs_qs[:100]),
            "hubs_count": hubs_qs.count(),
            "presets": presets,
            "presets_count": ChannelPreset.objects.count(),
            "q": q,
        })
        return context


# ==============================================================================
# 5. دفترکل توکن‌ها و موجودی حساب‌ها (/support/forward/tokens/)
# ==============================================================================
class ForwardTokenLedgerView(ForwardMonitoringMixin, TemplateView):
    template_name = "support/forward/tokens.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        tx_f = (self.request.GET.get("tx_type") or "").strip()

        accounts_qs = ForwardSubscriptionAccount.objects.select_related("user").order_by("-token_balance")
        tx_qs = ForwardTokenTransaction.objects.select_related("user").order_by("-pk")

        if q:
            accounts_qs = accounts_qs.filter(Q(user__phone_number__icontains=q) | Q(user__nickname__icontains=q))
            tx_qs = tx_qs.filter(Q(user__phone_number__icontains=q) | Q(user__nickname__icontains=q) | Q(description__icontains=q))
        if tx_f:
            tx_qs = tx_qs.filter(tx_type=tx_f)

        context.update({
            "accounts": list(accounts_qs[:80]),
            "transactions": list(tx_qs[:120]),
            "tx_choices": ForwardTokenTransaction.TxType.choices,
            "q": q,
            "tx_f": tx_f,
        })
        return context


# ==============================================================================
# 6. شبکه بازاریابی و افیلیت وین فوروارد (/support/forward/affiliates/)
#    - CEO/Dev: کل شبکه شرکا و بازاریابان
#    - شریک تجاری (is_winforward_partner): اکیداً فقط خودش و بازاریابان زیرمجموعه خودش!
# ==============================================================================
class ForwardAffiliatesView(ForwardMonitoringMixin, TemplateView):
    template_name = "support/forward/affiliates.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        is_top = bool(user.is_top_manager)

        codes_qs = ForwardReferralCode.objects.select_related("owner", "parent_partner").order_by("-pk")
        comm_qs = ForwardAffiliateCommission.objects.select_related(
            "order__user", "order__plan", "partner_user", "marketer_user"
        ).order_by("-pk")

        if not is_top:
            codes_qs = codes_qs.filter(Q(owner=user) | Q(parent_partner=user))
            comm_qs = comm_qs.filter(partner_user=user)

        partner_sum = int(comm_qs.aggregate(s=Sum("partner_amount"))["s"] or 0)
        marketer_sum = int(comm_qs.aggregate(s=Sum("marketer_amount"))["s"] or 0)

        context.update({
            "is_top_manager": is_top,
            "referral_codes": list(codes_qs[:100]),
            "commissions": list(comm_qs[:100]),
            "codes_count": codes_qs.count(),
            "commissions_count": comm_qs.count(),
            "partner_sum": partner_sum,
            "marketer_sum": marketer_sum,
        })
        return context


# ==============================================================================
# 7. داشبورد جامع مالی و تسهیم درآمد وین فوروارد (فقط CEO/Developer!)
# ==============================================================================
class ForwardFinanceDashboardView(LineFinanceMixin, TemplateView):
    template_name = "support/forward/finance.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now_g = timezone.now()
        j_today = jdatetime.date.today()
        cur_ym = (j_today.year, j_today.month)

        paid_orders = list(
            ForwardSubscriptionOrder.objects.select_related("user", "plan", "referral")
            .filter(status=ForwardSubscriptionOrder.Status.PAID)
            .order_by("created_at")
        )

        # نمودار فروش ۵ بازه‌ای (فقط بازه‌های دارای فروش > 0!)
        buckets_24h = defaultdict(int)
        buckets_7d = defaultdict(int)
        buckets_30d = defaultdict(int)
        buckets_6m = defaultdict(int)
        buckets_all = defaultdict(int)

        total_gross_all = 0
        total_gross_month = 0
        total_tokens_sold = 0
        total_bonus_tokens = 0
        plan_breakdown = defaultdict(lambda: {"name": "", "count": 0, "total": 0})

        cutoff_24h = now_g - timedelta(hours=24)
        cutoff_7d = now_g - timedelta(days=7)
        cutoff_30d = now_g - timedelta(days=30)
        cutoff_6m = now_g - timedelta(days=185)

        for o in paid_orders:
            amt = int(o.total_amount or 0)
            total_gross_all += amt
            total_tokens_sold += int(o.tokens_amount or 0)
            total_bonus_tokens += int(o.buyer_gift_tokens or 0) + int(o.referrer_gift_tokens or 0)
            pname = o.plan.name if o.plan_id else "سفارشی"
            plan_breakdown[pname]["name"] = pname
            plan_breakdown[pname]["count"] += 1
            plan_breakdown[pname]["total"] += amt

            gdt = _to_gregorian_dt(o.paid_at or o.created_at)
            jdt = _to_jalali_dt(o.paid_at or o.created_at)
            if not gdt or not jdt:
                continue
            if (jdt.year, jdt.month) == cur_ym:
                total_gross_month += amt
            if amt > 0:
                if gdt >= cutoff_24h:
                    buckets_24h[(jdt.year, jdt.month, jdt.day, jdt.hour)] += amt
                if gdt >= cutoff_7d:
                    buckets_7d[(jdt.year, jdt.month, jdt.day)] += amt
                if gdt >= cutoff_30d:
                    buckets_30d[(jdt.year, jdt.month, jdt.day)] += amt
                if gdt >= cutoff_6m:
                    buckets_6m[(jdt.year, jdt.month)] += amt
                buckets_all[(jdt.year, jdt.month)] += amt

        def _pack(bdict, fmt_fn):
            keys = sorted(k for k, v in bdict.items() if v > 0)
            vals = [bdict[k] for k in keys]
            return {"labels": [fmt_fn(k) for k in keys], "values": vals, "total": sum(vals)}

        sales_ranges = {
            "24h": _pack(buckets_24h, lambda k: f"{k[3]:02d}:00"),
            "7d": _pack(buckets_7d, lambda k: f"{k[2]} {JALALI_MONTHS[k[1]]}"),
            "30d": _pack(buckets_30d, lambda k: f"{k[2]} {JALALI_MONTHS[k[1]]}"),
            "6m": _pack(buckets_6m, lambda k: f"{JALALI_MONTHS[k[1]]} {str(k[0])[-2:]}"),
            "all": _pack(buckets_all, lambda k: f"{JALALI_MONTHS[k[1]]} {k[0]}"),
        }

        # تسهیم درآمد کامل از ForwardAffiliateCommission (۵ کارت + روند ۶ ماهه + درآمد فردبه‌فرد)
        comms = list(
            ForwardAffiliateCommission.objects.select_related(
                "order__user", "order__plan", "partner_user", "marketer_user"
            ).order_by("-pk")
        )

        split_all = {"ceo": 0, "dev": 0, "partner": 0, "marketer": 0, "maint": 0, "net_profit": 0}
        split_month = {"ceo": 0, "dev": 0, "partner": 0, "marketer": 0, "maint": 0}
        split_monthly_trend = defaultdict(lambda: {"ceo": 0, "dev": 0, "partner": 0, "marketer": 0, "maint": 0})
        person_ledger = {}

        def _add_person(key, name, phone, role_label, amount, is_cur_month):
            if amount <= 0:
                return
            if key not in person_ledger:
                person_ledger[key] = {
                    "name": name,
                    "phone": phone,
                    "role": role_label,
                    "orders": 0,
                    "month_amount": 0,
                    "total_amount": 0,
                }
            person_ledger[key]["orders"] += 1
            person_ledger[key]["total_amount"] += amount
            if is_cur_month:
                person_ledger[key]["month_amount"] += amount

        ceo_user = CustomUser.objects.filter(role=CustomUser.Role.CEO).first()
        dev_user = CustomUser.objects.filter(role=CustomUser.Role.DEVELOPER).first()
        ceo_name = (ceo_user.nickname or ceo_user.phone_number) if ceo_user else "مدیرعامل وینجاب"
        ceo_phone = ceo_user.phone_number if ceo_user else "—"
        dev_name = (dev_user.nickname or dev_user.phone_number) if dev_user else "توسعه‌دهنده ارشد"
        dev_phone = dev_user.phone_number if dev_user else "—"

        for c in comms:
            jdt = _to_jalali_dt(c.created_at)
            is_mo = bool(jdt and (jdt.year, jdt.month) == cur_ym)

            split_all["ceo"] += int(c.ceo_amount or 0)
            split_all["dev"] += int(c.developer_amount or 0)
            split_all["partner"] += int(c.partner_amount or 0)
            split_all["marketer"] += int(c.marketer_amount or 0)
            split_all["maint"] += int(c.server_maintenance or 0)
            split_all["net_profit"] += int(c.net_profit or 0)

            if is_mo:
                split_month["ceo"] += int(c.ceo_amount or 0)
                split_month["dev"] += int(c.developer_amount or 0)
                split_month["partner"] += int(c.partner_amount or 0)
                split_month["marketer"] += int(c.marketer_amount or 0)
                split_month["maint"] += int(c.server_maintenance or 0)

            if jdt:
                ym = (jdt.year, jdt.month)
                split_monthly_trend[ym]["ceo"] += int(c.ceo_amount or 0)
                split_monthly_trend[ym]["dev"] += int(c.developer_amount or 0)
                split_monthly_trend[ym]["partner"] += int(c.partner_amount or 0)
                split_monthly_trend[ym]["marketer"] += int(c.marketer_amount or 0)
                split_monthly_trend[ym]["maint"] += int(c.server_maintenance or 0)

            _add_person("role_ceo", ceo_name, ceo_phone, "مدیرعامل", int(c.ceo_amount or 0), is_mo)
            _add_person("role_dev", dev_name, dev_phone, "توسعه‌دهنده", int(c.developer_amount or 0), is_mo)

            if c.partner_user_id and c.partner_amount:
                pu = c.partner_user
                _add_person(f"partner_{pu.pk}", pu.nickname or pu.phone_number, pu.phone_number, "شریک تجاری", int(c.partner_amount), is_mo)
            if c.marketer_user_id and c.marketer_amount:
                mu = c.marketer_user
                _add_person(f"marketer_{mu.pk}", mu.nickname or mu.phone_number, mu.phone_number, "بازاریاب", int(c.marketer_amount), is_mo)

        trend_keys = sorted(
            k for k, v in split_monthly_trend.items()
            if (v["ceo"] + v["dev"] + v["partner"] + v["marketer"] + v["maint"]) > 0
        )[-6:]
        split_trend_labels = [f"{JALALI_MONTHS[k[1]]} {str(k[0])[-2:]}" for k in trend_keys]
        split_trend_datasets = [
            {"label": "مدیرعامل", "data": [split_monthly_trend[k]["ceo"] for k in trend_keys], "backgroundColor": "#fd5631", "borderRadius": 5},
            {"label": "توسعه‌دهنده", "data": [split_monthly_trend[k]["dev"] for k in trend_keys], "backgroundColor": "#7c5cff", "borderRadius": 5},
            {"label": "شرکای تجاری", "data": [split_monthly_trend[k]["partner"] for k in trend_keys], "backgroundColor": "#38bdf8", "borderRadius": 5},
            {"label": "بازاریابان", "data": [split_monthly_trend[k]["marketer"] for k in trend_keys], "backgroundColor": "#10d396", "borderRadius": 5},
            {"label": "نگهداری سیستم (۱۰٪)", "data": [split_monthly_trend[k]["maint"] for k in trend_keys], "backgroundColor": "#fdbc31", "borderRadius": 5},
        ]

        person_earnings = sorted(person_ledger.values(), key=lambda x: x["total_amount"], reverse=True)
        orders_count = len(paid_orders)
        aov = int(total_gross_all / orders_count) if orders_count else 0

        context.update({
            "current_month_label": f"{JALALI_MONTHS[cur_ym[1]]} {cur_ym[0]}",
            "total_gross_all": total_gross_all,
            "total_gross_month": total_gross_month,
            "total_tokens_sold": total_tokens_sold,
            "total_bonus_tokens": total_bonus_tokens,
            "orders_count": orders_count,
            "aov": aov,
            "plan_breakdown": sorted(plan_breakdown.values(), key=lambda x: x["total"], reverse=True),
            "split_all": split_all,
            "split_month": split_month,
            "person_earnings": person_earnings,
            "commissions_ledger": comms[:60],
            "paid_orders": list(reversed(paid_orders[-60:])),
            "sales_ranges_json": json.dumps(sales_ranges, ensure_ascii=False),
            "split_trend_labels_json": json.dumps(split_trend_labels, ensure_ascii=False),
            "split_trend_datasets_json": json.dumps(split_trend_datasets, ensure_ascii=False),
        })
        return context


class ForwardOrderDetailView(LineFinanceMixin, TemplateView):
    template_name = "support/forward/order_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        order = get_object_or_404(ForwardSubscriptionOrder.objects.select_related("user", "plan"), pk=kwargs["pk"])
        context.update({
            "order": order,
            "platforms_pretty": ", ".join(order.platforms) if isinstance(order.platforms, list) else str(order.platforms or "—"),
        })
        return context
