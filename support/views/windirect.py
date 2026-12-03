"""
پنل مانیتورینگ و مدیریت مالی اختصاصی لاین وین دایرکت (Support v2 — Phase 2)
- صفر اکشن تغییر دستی/شارژ (امنیت کامل)
- شریک تجاری وین دایرکت: دسترسی کامل مانیتورینگ، اما در افیلیت فقط زیرمجموعه خودش را می‌بیند و به مالی ۴۰۳ می‌گیرد.
- داشبورد مالی وین دایرکت (فقط مدیرعامل و توسعه‌دهنده): نمودار فروش ۵ بازه‌ای (فقط بازه‌های دارای داده) + ۵ کارت تسهیم + درآمد تفکیکی هر شخص.
"""
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta

import jdatetime
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.generic import TemplateView

from accounts.models import CustomUser
from payment.models import Invoice
from product.direct.automations.models import Automation, AutomationExecution
from product.direct.connections.models import InstagramConnection
from product.direct.subscriptions.models import (
    AffiliateCommission,
    ReferralCode,
    SubscriptionOrder,
    UserSubscription,
    WindirectCoupon,
)
from product.direct.tools.models import ConversationForm, FormSubmission, Showcase
from support.mixins import LineFinanceMixin, WindirectMonitoringMixin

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


def _order_payable(order: SubscriptionOrder) -> int:
    q = order.quote or {}
    for key in ("payable_amount", "total_amount", "final_amount", "amount"):
        val = q.get(key)
        if val is not None:
            try:
                return int(val)
            except (TypeError, ValueError):
                pass
    return int(getattr(order.offer, "price", 0) or 0)


def _order_discount(order: SubscriptionOrder) -> int:
    q = order.quote or {}
    for key in ("discount_amount", "total_discount"):
        val = q.get(key)
        if val is not None:
            try:
                return int(val)
            except (TypeError, ValueError):
                pass
    return 0



def _extract_exec_summary(payload) -> str:
    """استخراج ایمن خلاصه پاسخ یا متن خطا از JSONField بدون کرش در قالب جنگو."""
    if not isinstance(payload, dict):
        return "—"
    for key in ("error", "error_message", "message", "detail", "reason"):
        val = payload.get(key)
        if val:
            return str(val)[:95]
    if payload.get("send_success") is True:
        items_cnt = payload.get("items_count")
        stage = payload.get("stage") or "ارسال موفق"
        return f"{stage} ({items_cnt} آیتم)" if items_cnt else str(stage)
    if payload.get("stage"):
        return str(payload.get("stage"))[:95]
    return "—"

# ==============================================================================
# 1. داشبورد فرماندهی مانیتورینگ وین دایرکت (/support/windirect/)
# ==============================================================================
class WindirectSupportDashboardView(WindirectMonitoringMixin, TemplateView):
    template_name = "support/windirect/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()
        j_now = timezone.now()
        j_24h = j_now - timedelta(days=1)
        j_7d = j_now + timedelta(days=7)
        j_5d = j_now + timedelta(days=5)

        pages_qs = InstagramConnection.objects.select_related("owner")
        connected_pages = pages_qs.filter(status=InstagramConnection.Status.CONNECTED)
        connected_count = connected_pages.count()
        total_pages_count = pages_qs.count()

        # رادار هشدارهای عملیاتی
        expiring_tokens = list(
            connected_pages.filter(token_expires_at__isnull=False, token_expires_at__lte=j_7d)
            .order_by("token_expires_at")[:8]
        )
        pro_mismatch_pages = list(
            connected_pages.filter(followers_count__gt=30000, follower_tier=InstagramConnection.FollowerTier.ECONOMY)
            .order_by("-followers_count")[:8]
        )
        active_subs_qs = UserSubscription.objects.select_related("account__user").filter(ends_at__gte=j_now)
        active_subs_count = active_subs_qs.count()
        expiring_subs = list(active_subs_qs.filter(ends_at__lte=j_5d).order_by("ends_at")[:8])

        active_automations = Automation.objects.filter(is_active=True).count()
        total_showcases = Showcase.objects.count()
        total_forms = ConversationForm.objects.count()
        total_submissions = FormSubmission.objects.count()

        # آمار اجراهای ۲۴ ساعت اخیر و نمودار ۱۴ روز اخیر (فقط روزهای دارای داده)
        exec_24h = AutomationExecution.objects.filter(created_at__gte=j_24h)
        sent_24h = exec_24h.filter(status=AutomationExecution.Status.SENT).count()
        failed_24h = exec_24h.filter(status=AutomationExecution.Status.FAILED).count()
        total_24h = exec_24h.count()
        success_rate_24h = round((sent_24h / total_24h) * 100, 1) if total_24h > 0 else 100.0

        j_14d = j_now - timedelta(days=14)
        daily_sent = defaultdict(int)
        daily_failed = defaultdict(int)
        for ex in AutomationExecution.objects.filter(created_at__gte=j_14d).only("status", "created_at").iterator(chunk_size=500):
            jdt = _to_jalali_dt(ex.created_at)
            if not jdt:
                continue
            dkey = (jdt.year, jdt.month, jdt.day)
            if ex.status == AutomationExecution.Status.FAILED:
                daily_failed[dkey] += 1
            else:
                daily_sent[dkey] += 1

        active_days = sorted(set(daily_sent.keys()) | set(daily_failed.keys()))
        exec_labels = [f"{d[2]} {JALALI_MONTHS[d[1]]}" for d in active_days]
        exec_datasets = [
            {"label": "اجرای موفق", "data": [daily_sent[d] for d in active_days], "borderColor": "#10d396", "backgroundColor": "rgba(16,211,150,0.18)", "fill": True, "tension": 0.35},
            {"label": "اجرای ناموفق", "data": [daily_failed[d] for d in active_days], "borderColor": "#fd5631", "backgroundColor": "rgba(253,86,49,0.18)", "fill": True, "tension": 0.35},
        ]

        recent_errors = list(
            AutomationExecution.objects.select_related("automation__connection", "event")
            .filter(status=AutomationExecution.Status.FAILED)
            .order_by("-created_at")[:10]
        )
        for _ex in recent_errors:
            _ex.summary_text = _extract_exec_summary(_ex.response_payload)

        top_pages = list(
            connected_pages.annotate(rules_count=Count("automations", distinct=True))
            .order_by("-followers_count")[:8]
        )

        context.update({
            "is_top_manager": self.request.user.is_top_manager,
            "connected_count": connected_count,
            "total_pages_count": total_pages_count,
            "active_subs_count": active_subs_count,
            "active_automations": active_automations,
            "total_showcases": total_showcases,
            "total_forms": total_forms,
            "total_submissions": total_submissions,
            "sent_24h": sent_24h,
            "failed_24h": failed_24h,
            "success_rate_24h": success_rate_24h,
            "expiring_tokens": expiring_tokens,
            "pro_mismatch_pages": pro_mismatch_pages,
            "expiring_subs": expiring_subs,
            "recent_errors": recent_errors,
            "top_pages": top_pages,
            "exec_labels_json": json.dumps(exec_labels, ensure_ascii=False),
            "exec_datasets_json": json.dumps(exec_datasets, ensure_ascii=False),
        })
        return context


# ==============================================================================
# 2. مانیتورینگ پیج‌های متصل (/support/windirect/pages/)
# ==============================================================================
class WindirectPagesListView(WindirectMonitoringMixin, TemplateView):
    template_name = "support/windirect/pages.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        status_f = (self.request.GET.get("status") or "").strip()
        tier_f = (self.request.GET.get("tier") or "").strip()

        qs = InstagramConnection.objects.select_related("owner").annotate(
            rules_count=Count("automations", distinct=True)
        ).order_by("-updated_at")

        if q:
            qs = qs.filter(
                Q(username__icontains=q)
                | Q(owner__phone_number__icontains=q)
                | Q(owner__nickname__icontains=q)
            )
        if status_f:
            qs = qs.filter(status=status_f)
        if tier_f:
            qs = qs.filter(follower_tier=tier_f)

        context.update({
            "pages": list(qs[:120]),
            "total_count": qs.count(),
            "q": q,
            "status_f": status_f,
            "tier_f": tier_f,
            "status_choices": InstagramConnection.Status.choices,
            "tier_choices": InstagramConnection.FollowerTier.choices,
        })
        return context


# ==============================================================================
# 3. مانیتورینگ اتوماسیون‌ها، ویترین‌ها و فرم‌ها (/support/windirect/automations/)
# ==============================================================================
class WindirectAutomationsListView(WindirectMonitoringMixin, TemplateView):
    template_name = "support/windirect/automations.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        state_f = (self.request.GET.get("state") or "").strip()

        qs = Automation.objects.select_related("connection__owner").annotate(
            exec_count=Count("executions")
        ).order_by("-pk")

        if q:
            qs = qs.filter(
                Q(name__icontains=q)
                | Q(connection__username__icontains=q)
                | Q(connection__owner__phone_number__icontains=q)
            )
        if state_f == "active":
            qs = qs.filter(is_active=True)
        elif state_f == "inactive":
            qs = qs.filter(is_active=False)

        context.update({
            "automations": list(qs[:100]),
            "total_automations": Automation.objects.count(),
            "active_automations": Automation.objects.filter(is_active=True).count(),
            "showcases_count": Showcase.objects.count(),
            "forms_count": ConversationForm.objects.count(),
            "submissions_count": FormSubmission.objects.count(),
            "recent_submissions": list(FormSubmission.objects.select_related("form", "connection").order_by("-pk")[:15]),
            "q": q,
            "state_f": state_f,
        })
        return context


# ==============================================================================
# 4. عیب‌یابی اجراها و خطاها (/support/windirect/executions/)
# ==============================================================================
class WindirectExecutionsListView(WindirectMonitoringMixin, TemplateView):
    template_name = "support/windirect/executions.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        status_f = (self.request.GET.get("status") or "").strip()

        qs = AutomationExecution.objects.select_related(
            "automation__connection__owner", "event"
        ).order_by("-created_at")

        if q:
            qs = qs.filter(
                Q(automation__connection__username__icontains=q)
                | Q(automation__name__icontains=q)
                | Q(event__commenter_username__icontains=q)
            )
        if status_f:
            qs = qs.filter(status=status_f)

        # پرتکرارترین خطاهای ۲۴ ساعت اخیر
        j_24h = timezone.now() - timedelta(days=1)
        err_counter = Counter()
        for ex in AutomationExecution.objects.filter(
            status=AutomationExecution.Status.FAILED, created_at__gte=j_24h
        ).only("response_payload").iterator(chunk_size=400):
            payload = ex.response_payload or {}
            msg = str(payload.get("error") or payload.get("message") or payload.get("detail") or "خطای نامشخص")[:90]
            err_counter[msg] += 1

        exec_list = list(qs[:120])
        for _ex in exec_list:
            _ex.summary_text = _extract_exec_summary(_ex.response_payload)
        context.update({
            "executions": exec_list,
            "total_count": qs.count(),
            "top_errors_24h": err_counter.most_common(6),
            "q": q,
            "status_f": status_f,
            "status_choices": AutomationExecution.Status.choices,
        })
        return context


# ==============================================================================
# 5. اشتراک‌ها و سفارش‌ها (/support/windirect/subscriptions/)
# ==============================================================================
class WindirectSubscriptionsListView(WindirectMonitoringMixin, TemplateView):
    template_name = "support/windirect/subscriptions.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        j_now = timezone.now()

        subs_qs = UserSubscription.objects.select_related("account__user").order_by("-ends_at")
        orders_qs = SubscriptionOrder.objects.select_related("user", "offer__plan", "referral").order_by("-pk")

        if q:
            subs_qs = subs_qs.filter(
                Q(account__user__phone_number__icontains=q) | Q(account__user__nickname__icontains=q)
            )
            orders_qs = orders_qs.filter(
                Q(user__phone_number__icontains=q) | Q(user__nickname__icontains=q)
            )

        orders_enriched = []
        for o in orders_qs[:80]:
            orders_enriched.append({
                "obj": o,
                "payable": _order_payable(o),
                "discount": _order_discount(o),
            })

        context.update({
            "active_subs": list(subs_qs.filter(ends_at__gte=j_now)[:80]),
            "expired_subs_count": subs_qs.filter(ends_at__lt=j_now).count(),
            "orders": orders_enriched,
            "q": q,
        })
        return context


# ==============================================================================
# 6. شبکه بازاریابی و افیلیت (/support/windirect/affiliates/)
#    - CEO/Dev: کل شبکه شرکا و بازاریابان
#    - شریک تجاری (is_windirect_partner): اکیداً فقط خودش و بازاریابان زیرمجموعه خودش!
# ==============================================================================
class WindirectAffiliatesView(WindirectMonitoringMixin, TemplateView):
    template_name = "support/windirect/affiliates.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        is_top = bool(user.is_top_manager)

        codes_qs = ReferralCode.objects.select_related("owner", "parent_partner").order_by("-pk")
        comm_qs = AffiliateCommission.objects.select_related(
            "order__user", "partner_user", "marketer_user"
        ).order_by("-pk")

        if not is_top:
            # محدودیت اکید برای شریک تجاری: فقط کد خودش + بازاریابان زیرمجموعه خودش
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
# 7. داشبورد جامع مالی و تسهیم درآمد وین دایرکت (/support/windirect/finance/)
#    اکیداً فقط مدیرعامل و توسعه‌دهنده (LineFinanceMixin -> 403 برای شریک تجاری!)
# ==============================================================================
class WindirectFinanceDashboardView(LineFinanceMixin, TemplateView):
    template_name = "support/windirect/finance.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now_g = timezone.now()
        j_today = jdatetime.date.today()
        cur_ym = (j_today.year, j_today.month)

        paid_orders = list(
            SubscriptionOrder.objects.select_related("user", "offer__plan", "referral")
            .filter(status=SubscriptionOrder.Status.PAID)
            .order_by("created_at")
        )

        # ---- الف) نمودار فروش ۵ بازه‌ای (فقط بازه‌های دارای داده > 0!) ----
        buckets_24h = defaultdict(int)   # (j_y, j_m, j_d, hour) -> sum
        buckets_7d = defaultdict(int)    # (j_y, j_m, j_d) -> sum
        buckets_30d = defaultdict(int)   # (j_y, j_m, j_d) -> sum
        buckets_6m = defaultdict(int)    # (j_y, j_m) -> sum
        buckets_all = defaultdict(int)   # (j_y, j_m) -> sum

        total_gross_all = 0
        total_gross_month = 0
        total_discount_all = 0
        kind_totals = defaultdict(int)
        kind_counts = defaultdict(int)

        cutoff_24h = now_g - timedelta(hours=24)
        cutoff_7d = now_g - timedelta(days=7)
        cutoff_30d = now_g - timedelta(days=30)
        cutoff_6m = now_g - timedelta(days=185)

        for order in paid_orders:
            amt = _order_payable(order)
            disc = _order_discount(order)
            total_gross_all += amt
            total_discount_all += disc
            kind_totals[order.kind] += amt
            kind_counts[order.kind] += 1

            gdt = _to_gregorian_dt(order.settled_at or order.created_at)
            jdt = _to_jalali_dt(order.settled_at or order.created_at)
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

        def _pack_series(bucket_dict, fmt_fn):
            keys = sorted(k for k, v in bucket_dict.items() if v > 0)
            vals = [bucket_dict[k] for k in keys]
            return {
                "labels": [fmt_fn(k) for k in keys],
                "values": vals,
                "total": sum(vals),
                "count": len(vals),
            }

        sales_ranges = {
            "24h": _pack_series(buckets_24h, lambda k: f"{k[3]:02d}:00"),
            "7d": _pack_series(buckets_7d, lambda k: f"{k[2]} {JALALI_MONTHS[k[1]]}"),
            "30d": _pack_series(buckets_30d, lambda k: f"{k[2]} {JALALI_MONTHS[k[1]]}"),
            "6m": _pack_series(buckets_6m, lambda k: f"{JALALI_MONTHS[k[1]]} {str(k[0])[-2:]}"),
            "all": _pack_series(buckets_all, lambda k: f"{JALALI_MONTHS[k[1]]} {k[0]}"),
        }

        orders_count = len(paid_orders)
        aov = int(total_gross_all / orders_count) if orders_count else 0

        # ---- ب) تسهیم درآمد کامل از AffiliateCommission (۵ کارت + روند ۶ ماهه + درآمد تک‌تک افراد!) ----
        comms = list(
            AffiliateCommission.objects.select_related("order__user", "partner_user", "marketer_user")
            .order_by("-pk")
        )

        split_all = {"ceo": 0, "dev": 0, "partner": 0, "marketer": 0, "maint": 0, "api": 0, "net_profit": 0}
        split_month = {"ceo": 0, "dev": 0, "partner": 0, "marketer": 0, "maint": 0}
        split_monthly_trend = defaultdict(lambda: {"ceo": 0, "dev": 0, "partner": 0, "marketer": 0, "maint": 0})

        # درآمد فردبه‌فرد (تک‌تک اشخاص)
        person_ledger = {}

        def _add_person(key, name, phone, role_label, badge_cls, amount, is_cur_month):
            if amount <= 0:
                return
            if key not in person_ledger:
                person_ledger[key] = {
                    "name": name,
                    "phone": phone,
                    "role": role_label,
                    "badge": badge_cls,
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
            split_all["api"] += int(c.api_cost or 0)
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

            _add_person("role_ceo", ceo_name, ceo_phone, "مدیرعامل", "is-orange", int(c.ceo_amount or 0), is_mo)
            _add_person("role_dev", dev_name, dev_phone, "توسعه‌دهنده", "is-purple", int(c.developer_amount or 0), is_mo)

            if c.partner_user_id and c.partner_amount:
                pu = c.partner_user
                _add_person(f"partner_{pu.pk}", pu.nickname or pu.phone_number, pu.phone_number, "شریک تجاری", "is-sky", int(c.partner_amount), is_mo)
            if c.marketer_user_id and c.marketer_amount:
                mu = c.marketer_user
                _add_person(f"marketer_{mu.pk}", mu.nickname or mu.phone_number, mu.phone_number, "بازاریاب", "is-emerald", int(c.marketer_amount), is_mo)

        # روند تسهیم (فقط ماه‌های دارای داده)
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
            {"label": "نگهداری سیستم", "data": [split_monthly_trend[k]["maint"] for k in trend_keys], "backgroundColor": "#fdbc31", "borderRadius": 5},
        ]

        person_earnings = sorted(person_ledger.values(), key=lambda x: x["total_amount"], reverse=True)
        coupons = list(WindirectCoupon.objects.order_by("-is_active", "-pk")[:30])

        context.update({
            "current_month_label": f"{JALALI_MONTHS[cur_ym[1]]} {cur_ym[0]}",
            "total_gross_all": total_gross_all,
            "total_gross_month": total_gross_month,
            "total_discount_all": total_discount_all,
            "orders_count": orders_count,
            "aov": aov,
            "purchase_total": kind_totals[SubscriptionOrder.Kind.PURCHASE],
            "purchase_count": kind_counts[SubscriptionOrder.Kind.PURCHASE],
            "upgrade_total": kind_totals[SubscriptionOrder.Kind.UPGRADE] + kind_totals[SubscriptionOrder.Kind.UPGRADE_RENEW],
            "upgrade_count": kind_counts[SubscriptionOrder.Kind.UPGRADE] + kind_counts[SubscriptionOrder.Kind.UPGRADE_RENEW],
            # ۵ کارت تسهیم
            "split_all": split_all,
            "split_month": split_month,
            # درآمد تک‌تک اشخاص
            "person_earnings": person_earnings,
            # دفترکل تسهیم و کوپن‌ها
            "commissions_ledger": comms[:60],
            "coupons": coupons,
            # نمودارهای JSON
            "sales_ranges_json": json.dumps(sales_ranges, ensure_ascii=False),
            "split_trend_labels_json": json.dumps(split_trend_labels, ensure_ascii=False),
            "split_trend_datasets_json": json.dumps(split_trend_datasets, ensure_ascii=False),
        })
        return context


# ==============================================================================
# 8. صفحات جزئیات وین دایرکت (Page, Automation, Execution, SubscriptionOrder)
# ==============================================================================
class WindirectPageDetailView(WindirectMonitoringMixin, TemplateView):
    template_name = "support/windirect/page_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        page = get_object_or_404(InstagramConnection.objects.select_related("owner"), pk=kwargs["pk"])
        automations = list(page.automations.annotate(exec_count=Count("executions")).order_by("-pk"))
        executions = list(
            AutomationExecution.objects.select_related("automation", "event")
            .filter(automation__connection=page)
            .order_by("-created_at")[:30]
        )
        for ex in executions:
            ex.summary_text = _extract_exec_summary(ex.response_payload)
        context.update({
            "page": page,
            "automations": automations,
            "executions": executions,
        })
        return context


class WindirectAutomationDetailView(WindirectMonitoringMixin, TemplateView):
    template_name = "support/windirect/automation_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        automation = get_object_or_404(
            Automation.objects.select_related("connection__owner")
            .prefetch_related("keywords", "response_items", "comment_replies"),
            pk=kwargs["pk"],
        )
        executions = list(
            automation.executions.select_related("event").order_by("-created_at")[:30]
        )
        for ex in executions:
            ex.summary_text = _extract_exec_summary(ex.response_payload)
        context.update({
            "automation": automation,
            "executions": executions,
        })
        return context


class WindirectExecutionDetailView(WindirectMonitoringMixin, TemplateView):
    template_name = "support/windirect/execution_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        ex = get_object_or_404(
            AutomationExecution.objects.select_related("automation__connection__owner", "event"),
            pk=kwargs["pk"],
        )
        ex.summary_text = _extract_exec_summary(ex.response_payload)
        context.update({
            "execution": ex,
            "payload_pretty": json.dumps(ex.response_payload or {}, ensure_ascii=False, indent=2),
        })
        return context


class WindirectOrderDetailView(WindirectMonitoringMixin, TemplateView):
    template_name = "support/windirect/order_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        order = get_object_or_404(
            SubscriptionOrder.objects.select_related("user", "offer__plan", "referral__owner"),
            pk=kwargs["pk"],
        )
        commission = None
        if self.request.user.is_top_manager:
            commission = getattr(order, "affiliate_commission", None)
        context.update({
            "order": order,
            "payable": _order_payable(order),
            "discount": _order_discount(order),
            "quote_pretty": json.dumps(order.quote or {}, ensure_ascii=False, indent=2),
            "commission": commission,
            "is_top_manager": self.request.user.is_top_manager,
        })
        return context
