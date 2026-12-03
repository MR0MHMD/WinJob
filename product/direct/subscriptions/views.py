"""صفحات سازنده سبد اشتراک فالوورمحور، چک‌اوت با کد معرف، وضعیت اشتراک و پنل محرمانه بازاریابی."""

from __future__ import annotations

from datetime import timedelta
import json
import logging
from math import ceil
import re
from zoneinfo import ZoneInfo

import jdatetime
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from payment import constants
from payment.services.create_invoice import create_subscription_invoice
from payment.services.subscription_payment import (
    pay_subscription_wallet,
    start_subscription_gateway,
)
from payment.services.zarinpal_flow import (
    _zarinpal_sandbox_enabled,
    prepare_gateway_bridge,
)
from product.direct.constants import TRIAL_DURATION_DAYS
from product.direct.subscriptions.models import (
    AffiliateCommission,
    ReferralCode,
    SubscriptionOffer,
    SubscriptionOrder,
    SubscriptionPlan,
)
from .forms import SubscriptionPaymentForm
from .services import (
    _as_datetime,
    account_for,
    activate_trial,
    calculate_bundle_price,
    create_bundle_order,
    create_order,
    current_period,
    period_page_quotas,
    remaining_periods,
    update_order_referral,
)

logger = logging.getLogger(__name__)
_CODE_RE = re.compile(r"^[A-Z0-9_-]{3,40}$")


def _get_wallet_balance(user) -> int:
    try:
        wallet = getattr(user, "wallet", None)
        if wallet is not None and hasattr(wallet, "balance"):
            return int(wallet.balance or 0)
    except Exception:
        pass
    return 0


def _context(user):
    account = account_for(user)
    return {
        "noindex": True,
        "section": "subscription",
        "account": account,
        "active": current_period(user),
        "sandbox": _zarinpal_sandbox_enabled(),
    }


@login_required(login_url="accounts:login")
def plans(request):
    """صفحه سازنده پویا سبد اشتراک (پیج‌های اقتصادی و حرفه‌ای + دوره ۱، ۳ و ۱۲ ماهه)."""
    now = timezone.now()
    context = _context(request.user)
    account = context["account"]

    periods = remaining_periods(account, now)
    paid_periods = [p for p in periods if p.kind != "trial"]

    active_paid_info = None
    cur_eco = 0
    cur_pro = 0
    cur_credit_daily = 0.0
    remaining_days = 0
    if paid_periods:
        last_end = _as_datetime(paid_periods[-1].ends_at)
        remaining_days = max(1, ceil((last_end - now).total_seconds() / 86400))
        quotas = period_page_quotas(paid_periods[-1])
        cur_eco = quotas["economy_pages"]
        cur_pro = quotas["pro_pages"]
        cur_credit_daily = float(paid_periods[-1].credit_daily or 0)
        active_paid_info = {
            "plan_name": paid_periods[-1].plan_name,
            "economy_pages": cur_eco,
            "pro_pages": cur_pro,
            "total_pages": quotas["max_pages"],
            "duration_days": paid_periods[0].duration_days,
            "remaining_days": remaining_days,
            "ends_at": paid_periods[-1].ends_at,
        }

    trial_plan = SubscriptionPlan.objects.filter(is_active=True, is_trial=True).prefetch_related("offers").first()
    trial_offer = (
        next(
            (o for o in trial_plan.offers.all() if o.is_active and o.duration_days == TRIAL_DURATION_DAYS),
            None,
        )
        if trial_plan
        else None
    )

    # قیمت نمونه ۱ پیج برای نمایش شفاف روی کارت‌های معرفی دو دسته
    eco_1m = calculate_bundle_price(1, 0, 30)
    pro_1m = calculate_bundle_price(0, 1, 30)

    pricing_config = {
        "economy_base": constants.WINDIRECT_ECONOMY_MONTHLY_PRICE,
        "economy_extra": int(constants.WINDIRECT_ECONOMY_MONTHLY_PRICE * float(constants.WINDIRECT_EXTRA_PAGE_RATIO)),
        "pro_base": constants.WINDIRECT_PRO_MONTHLY_PRICE,
        "pro_extra": int(constants.WINDIRECT_PRO_MONTHLY_PRICE * float(constants.WINDIRECT_EXTRA_PAGE_RATIO)),
        "tier_multipliers": [float(m) for m in constants.WINDIRECT_TIER_MULTIPLIERS],
        "follower_threshold": constants.WINDIRECT_FOLLOWER_PRO_THRESHOLD,
        "durations": {
            "30": {"months": 1, "discount": 0, "label": "یک‌ماهه"},
            "90": {"months": 3, "discount": 7, "label": "سه‌ماهه"},
            "365": {"months": 12, "discount": 10, "label": "یک‌ساله"},
        },
        "has_active_paid": bool(paid_periods),
        "current_economy": cur_eco,
        "current_pro": cur_pro,
        "remaining_days": remaining_days,
        "current_duration_days": paid_periods[0].duration_days if paid_periods else 30,
        "current_credit_daily": cur_credit_daily,
        "pending_mismatch_penalty": int(account.pending_mismatch_penalty or 0),
    }

    context.update(
        {
            "trial_days": TRIAL_DURATION_DAYS,
            "trial_plan": trial_plan,
            "trial_offer": trial_offer,
            "active_paid_info": active_paid_info,
            "eco_1m": eco_1m,
            "pro_1m": pro_1m,
            "pricing_config_json": json.dumps(pricing_config),
            "pending_mismatch_penalty": int(account.pending_mismatch_penalty or 0),
            "default_eco": cur_eco if paid_periods else 1,
            "default_pro": (cur_pro + 1 if account.pending_mismatch_penalty > 0 else cur_pro) if paid_periods else 0,
            "default_duration": paid_periods[0].duration_days if paid_periods else 30,
        }
    )
    return render(request, "product/direct/subscriptions/plans.html", context)


@login_required(login_url="accounts:login")
@require_POST
def bundle_checkout(request):
    """دریافت سبد پیج‌های انتخابی (اقتصادی + حرفه‌ای + مدت + نوع) و ساخت/ویرایش تک‌سفارش باز."""
    try:
        eco = int(request.POST.get("economy_pages", 0))
        pro = int(request.POST.get("pro_pages", 0))
        duration_days = int(request.POST.get("duration_days", 30))
    except (TypeError, ValueError):
        messages.error(request, "مقادیر انتخاب‌شده برای تعداد پیج یا مدت اشتراک نامعتبر است.")
        return redirect("direct:plans")

    kind = (request.POST.get("kind") or "purchase").strip()
    if kind not in ("purchase", "upgrade", "upgrade_renew"):
        kind = "purchase"
    referral_code = (request.POST.get("referral_code") or "").strip().upper()

    try:
        order = create_bundle_order(
            request.user,
            economy_pages=eco,
            pro_pages=pro,
            duration_days=duration_days,
            kind=kind,
            referral_code=referral_code,
        )
        create_subscription_invoice(order)
    except ValidationError as error:
        messages.error(request, error.messages[0] if error.messages else str(error))
        return redirect("direct:plans")

    return redirect("direct:subscription_checkout", order_pk=order.pk)


@login_required(login_url="accounts:login")
@require_POST
def trial(request, pk):
    """دورهٔ رایگان تنها با اقدام صریح مالک فعال می‌شود."""
    offer = get_object_or_404(SubscriptionOffer, pk=pk)
    try:
        activate_trial(request.user, offer)
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("direct:plans")
    messages.success(request, f"دورهٔ رایگان {TRIAL_DURATION_DAYS} روزهٔ وین دایرکت فعال شد.")
    return redirect("direct:subscription")


@login_required(login_url="accounts:login")
@require_http_methods(["GET", "POST"])
def checkout(request, offer_pk=None, order_pk=None):
    """صفحهٔ تأیید، ثبت کد معرف و پرداخت سفارش اشتراک."""
    if offer_pk is not None:
        offer = get_object_or_404(
            SubscriptionOffer.objects.select_related("plan"),
            pk=offer_pk,
            is_active=True,
            plan__is_active=True,
            plan__is_trial=False,
        )
        kind = request.GET.get("kind", "purchase")
        if kind not in ("purchase", "upgrade", "upgrade_renew"):
            kind = "purchase"
        try:
            order = create_order(request.user, offer, kind=kind)
            create_subscription_invoice(order)
        except ValidationError as error:
            messages.error(request, error.messages[0])
            return redirect("direct:plans")
        return redirect("direct:subscription_checkout", order_pk=order.pk)

    order = get_object_or_404(
        SubscriptionOrder.objects.select_related("offer__plan", "referral"),
        pk=order_pk,
        user=request.user,
    )
    invoice = getattr(order, "invoice", None)
    if invoice is None:
        invoice = create_subscription_invoice(order)

    if order.status != "pending":
        context = _context(request.user)
        context.update(order=order, invoice=invoice, form=None)
        return render(request, "product/direct/subscriptions/checkout.html", context)

    form = SubscriptionPaymentForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            if form.cleaned_data["method"] == "wallet":
                pay_subscription_wallet(order, request.user)
                messages.success(request, "پرداخت و فعال‌سازی اشتراک انجام شد.")
                return redirect("payment:invoice_detail", invoice_id=invoice.pk)
            url = start_subscription_gateway(order, request.user)
            return redirect(prepare_gateway_bridge(request, url))
        except ValidationError as error:
            messages.error(request, error.messages[0] if error.messages else str(error))
            return redirect("direct:subscription_checkout", order_pk=order.pk)
        except Exception:
            logger.exception("خطای شروع پرداخت اشتراک %s", order.pk)
            messages.error(
                request,
                "شروع پرداخت درگاه ممکن نشد. بعداً دوباره تلاش کنید؛ اشتراک هنوز فعال نشده است.",
            )
            return redirect("direct:subscription_checkout", order_pk=order.pk)

    context = _context(request.user)
    context.update(
        order=order,
        invoice=invoice,
        form=form,
        wallet_balance=_get_wallet_balance(request.user),
    )
    return render(request, "product/direct/subscriptions/checkout.html", context)


@login_required(login_url="accounts:login")
@require_POST
def apply_referral(request, pk):
    """اعمال کد معرف روی سفارش در انتظار پرداخت (اعطای ۳ روز هدیه رایگان + تسهیم بازاریابی)."""
    order = get_object_or_404(
        SubscriptionOrder,
        pk=pk,
        user=request.user,
        status=SubscriptionOrder.Status.PENDING,
    )
    try:
        body = json.loads(request.body)
        code = (body.get("code") or "").strip().upper()
    except (json.JSONDecodeError, AttributeError):
        return JsonResponse({"success": False, "message": "درخواست نامعتبر است."}, status=400)

    if not code:
        return JsonResponse({"success": False, "message": "لطفاً کد معرف را وارد کنید."}, status=400)

    try:
        order = update_order_referral(order, request.user, code)
    except ValidationError as error:
        return JsonResponse(
            {"success": False, "message": error.messages[0] if error.messages else str(error)},
            status=400,
        )

    q = order.quote
    return JsonResponse(
        {
            "success": True,
            "message": f"کد معرف «{q['referral_code']}» اعمال شد — {q['buyer_gift_days']} روز اشتراک رایگان پس از پرداخت به شما هدیه داده می‌شود.",
            "referral_code": q["referral_code"],
            "buyer_gift_days": q["buyer_gift_days"],
            "quote": {
                "base": q["base"],
                "net": q["net"],
                "vat": q["vat"],
                "total": q["total"],
            },
        }
    )


@login_required(login_url="accounts:login")
@require_POST
def remove_referral(request, pk):
    """حذف کد معرف از سفارش در انتظار پرداخت."""
    order = get_object_or_404(
        SubscriptionOrder,
        pk=pk,
        user=request.user,
        status=SubscriptionOrder.Status.PENDING,
    )
    try:
        order = update_order_referral(order, request.user, "")
    except ValidationError as error:
        return JsonResponse(
            {"success": False, "message": error.messages[0] if error.messages else str(error)},
            status=400,
        )

    q = order.quote
    return JsonResponse(
        {
            "success": True,
            "message": "کد معرف حذف شد.",
            "quote": {
                "base": q["base"],
                "net": q["net"],
                "vat": q["vat"],
                "total": q["total"],
            },
        }
    )


@login_required(login_url="accounts:login")
def subscription(request):
    """دوره‌های فعال و آتی، ظرفیت اقتصادی/حرفه‌ای، روزهای هدیه و کد معرف."""
    context = _context(request.user)
    context["periods"] = remaining_periods(context["account"])
    context["total_days_remaining"] = (
        max(
            0,
            ceil(
                (
                    _as_datetime(context["periods"][-1].ends_at) - timezone.now()
                ).total_seconds()
                / 86400
            ),
        )
        if context["periods"]
        else 0
    )
    context["gifts"] = (
        context["account"]
        .gifts.select_related("redemption", "period")
        .order_by("-pk")[:20]
    )
    context["referral"] = getattr(request.user, "windirect_referral_code", None)
    context["orders"] = Paginator(
        SubscriptionOrder.objects.filter(user=request.user).select_related(
            "offer__plan", "invoice"
        ),
        15,
    ).get_page(request.GET.get("page"))

    from product.direct.connections.models import InstagramConnection

    active_sub = context.get("active")
    quotas = period_page_quotas(active_sub)
    days_total = int(active_sub.duration_days) if active_sub and active_sub.duration_days else 0
    days_left = context["total_days_remaining"]
    days_elapsed = max(0, days_total - days_left) if days_total else 0
    active_ends_iso = _as_datetime(active_sub.ends_at).isoformat() if active_sub and active_sub.ends_at else ""
    allowed_pages = quotas["max_pages"]
    connected_pages_count = InstagramConnection.objects.filter(
        owner=request.user,
        status=InstagramConnection.Status.CONNECTED,
    ).count()
    pages_pct = min(100, round((connected_pages_count / allowed_pages) * 100)) if allowed_pages else 0

    context.update(
        {
            "active_ends_iso": active_ends_iso,
            "days_total": days_total,
            "days_elapsed": days_elapsed,
            "allowed_pages": allowed_pages,
            "allowed_economy_pages": quotas["economy_pages"],
            "allowed_pro_pages": quotas["pro_pages"],
            "connected_pages_count": connected_pages_count,
            "pages_pct": pages_pct,
        }
    )
    return render(request, "product/direct/subscriptions/current.html", context)


@login_required(login_url="accounts:login")
def order_detail(request, pk):
    order = get_object_or_404(SubscriptionOrder, pk=pk, user=request.user)
    invoice = getattr(order, "invoice", None)
    if invoice is not None:
        return redirect("payment:invoice_detail", invoice_id=invoice.pk)
    return redirect("direct:subscription")


@login_required(login_url="accounts:login")
@require_POST
def cancel_order(request, pk):
    with transaction.atomic():
        order = get_object_or_404(
            SubscriptionOrder.objects.select_for_update(), pk=pk, user=request.user
        )
        if order.status == "pending":
            order.status = "cancelled"
            order.settled_at = timezone.now()
            order.save(update_fields=["status", "settled_at"])
            inv = getattr(order, "invoice", None)
            if inv is not None:
                from payment.models import Payment

                inv.payments.filter(status=Payment.Status.PENDING).update(status=Payment.Status.FAILED)
            messages.info(request, "سفارش با موفقیت لغو شد.")
    return redirect("direct:subscription")


# ==============================================================================
# پنل اختصاصی و محرمانه بازاریابی (شریک تجاری و بازاریاب‌های زیرمجموعه)
# ==============================================================================


def _get_affiliate_code(user) -> ReferralCode | None:
    ref = ReferralCode.objects.select_related("parent_partner").filter(owner=user).first()
    if ref and ref.role in (ReferralCode.Role.PARTNER, ReferralCode.Role.MARKETER):
        return ref
    return None


@login_required(login_url="accounts:login")
def affiliate_dashboard(request):
    """
    پنل بازاریابی وین دایرکت با محرمانگی کامل:
    - شریک تجاری (PARTNER): درآمد خودش (مستقیم + ۲۰٪ تیم + ۲۰٪ تمدید مادام‌العمر + ۲۰٪ نسل ۱) + جدول عملکرد تک‌تک زیرمجموعه‌ها + مدیریت تیم.
    - بازاریاب زیرمجموعه (MARKETER): صرفاً کد معرف، فروش‌ها و درآمد خودش (هیچ دسترسی به درآمد شریک بالادستی یا همکاران ندارد).
    """
    ref = _get_affiliate_code(request.user)
    if ref is None:
        messages.warning(request, "حساب شما به پنل بازاریابی وین دایرکت دسترسی ندارد.")
        return redirect("direct:dashboard")

    is_partner = ref.role == ReferralCode.Role.PARTNER
    context = _context(request.user)
    context["section"] = "affiliate"
    context["referral"] = ref
    context["is_partner"] = is_partner
    context["wallet_balance"] = _get_wallet_balance(request.user)

    if is_partner:
        qs = AffiliateCommission.objects.filter(partner_user=request.user).select_related(
            "order__user", "marketer_user"
        )
        agg = qs.aggregate(
            total_sales=Count("id"),
            total_income=Sum("partner_amount"),
            total_team_income=Sum("marketer_amount"),
        )
        direct_income = qs.filter(scenario=AffiliateCommission.Scenario.PARTNER_DIRECT).aggregate(
            s=Sum("partner_amount")
        )["s"] or 0
        team_override_income = qs.filter(scenario=AffiliateCommission.Scenario.MARKETER_SUB).aggregate(
            s=Sum("partner_amount")
        )["s"] or 0
        renewal_network_income = qs.filter(
            scenario__in=(
                AffiliateCommission.Scenario.LIFETIME_RENEWAL,
                AffiliateCommission.Scenario.CUSTOMER_FROM_NETWORK,
            )
        ).aggregate(s=Sum("partner_amount"))["s"] or 0

        # عملکرد زیرمجموعه‌ها (فقط متعلق به همین شریک تجاری)
        sub_codes = list(
            ReferralCode.objects.filter(
                role=ReferralCode.Role.MARKETER,
                parent_partner=request.user,
            ).select_related("owner").order_by("-created_at")
        )
        marketer_stats = []
        for sc in sub_codes:
            m_agg = qs.filter(marketer_user=sc.owner).aggregate(
                sales_count=Count("id"),
                marketer_earned=Sum("marketer_amount"),
                partner_earned=Sum("partner_amount"),
            )
            marketer_stats.append(
                {
                    "ref": sc,
                    "owner": sc.owner,
                    "sales_count": m_agg["sales_count"] or 0,
                    "marketer_earned": m_agg["marketer_earned"] or 0,
                    "partner_earned": m_agg["partner_earned"] or 0,
                }
            )

        context.update(
            {
                "total_sales": agg["total_sales"] or 0,
                "total_income": agg["total_income"] or 0,
                "direct_income": direct_income,
                "team_override_income": team_override_income,
                "renewal_network_income": renewal_network_income,
                "marketer_stats": marketer_stats,
                "recent_commissions": qs[:25],
            }
        )
    else:
        # محرمانگی مطلق: بازاریاب زیرمجموعه فقط رکوردهای خودش و فقط ستون marketer_amount را می‌بیند
        qs = AffiliateCommission.objects.filter(marketer_user=request.user).select_related(
            "order__user"
        )
        agg = qs.aggregate(
            total_sales=Count("id"),
            total_income=Sum("marketer_amount"),
        )
        context.update(
            {
                "total_sales": agg["total_sales"] or 0,
                "total_income": agg["total_income"] or 0,
                "recent_commissions": qs[:25],
            }
        )

    return render(request, "product/direct/subscriptions/affiliate_dashboard.html", context)


@login_required(login_url="accounts:login")
def affiliate_chart_api(request):
    """دادهٔ JSON نمودارهای Chart.js پنل بازاریابی (فقط روزهای دارای داده، بدون محور منفی)."""
    ref = _get_affiliate_code(request.user)
    if ref is None:
        return JsonResponse({"error": "forbidden"}, status=403)

    is_partner = ref.role == ReferralCode.Role.PARTNER
    tehran = ZoneInfo("Asia/Tehran")
    now_local = timezone.now().astimezone(tehran)
    days_window = 30
    day_keys = []
    day_label_map = {}
    for offset in range(days_window - 1, -1, -1):
        d = (now_local - timedelta(days=offset)).date()
        day_keys.append(d)
        jd = jdatetime.date.fromgregorian(date=d)
        day_label_map[d] = f"{jd.month:02d}/{jd.day:02d}"

    income_by_day = {d: 0 for d in day_keys}
    sales_by_day = {d: 0 for d in day_keys}

    cutoff = timezone.now() - timedelta(days=days_window)
    if is_partner:
        rows = AffiliateCommission.objects.filter(
            partner_user=request.user,
            created_at__gte=cutoff,
        ).select_related("marketer_user")
        scenario_totals = {
            "فروش مستقیم من (۵۰٪)": 0,
            "سهم از تیم بازاریابی (۲۰٪)": 0,
            "تمدید مادام‌العمر و نسل ۱ (۲۰٪)": 0,
        }
        sub_refs_by_uid = {
            sc.owner_id: sc
            for sc in ReferralCode.objects.filter(
                role=ReferralCode.Role.MARKETER,
                parent_partner=request.user,
            ).select_related("owner")
        }
        marketer_buckets: dict[int, dict] = {}
        for r in rows:
            dt = _as_datetime(r.created_at).astimezone(tehran).date()
            amt = max(0, int(r.partner_amount or 0))
            if dt in income_by_day:
                income_by_day[dt] += amt
                sales_by_day[dt] += 1
            if r.scenario == AffiliateCommission.Scenario.PARTNER_DIRECT:
                scenario_totals["فروش مستقیم من (۵۰٪)"] += amt
            elif r.scenario == AffiliateCommission.Scenario.MARKETER_SUB and r.marketer_user_id:
                scenario_totals["سهم از تیم بازاریابی (۲۰٪)"] += amt
                uid = r.marketer_user_id
                m_user = r.marketer_user
                if uid not in marketer_buckets:
                    sub_ref = sub_refs_by_uid.get(uid)
                    nick = (getattr(m_user, "nickname", "") or "").strip()
                    phone = (getattr(m_user, "phone_number", "") or "").strip()
                    code = sub_ref.code if sub_ref else ""
                    if nick:
                        short_label = nick
                    elif code:
                        short_label = code
                    else:
                        short_label = phone or f"بازاریاب #{uid}"
                    marketer_buckets[uid] = {
                        "label": short_label,
                        "name": nick or "بازاریاب تیم",
                        "phone": phone,
                        "code": code,
                        "sales": 0,
                        "marketer_earned": 0,
                        "partner_earned": 0,
                    }
                marketer_buckets[uid]["sales"] += 1
                marketer_buckets[uid]["marketer_earned"] += max(0, int(r.marketer_amount or 0))
                marketer_buckets[uid]["partner_earned"] += amt
            else:
                scenario_totals["تمدید مادام‌العمر و نسل ۱ (۲۰٪)"] += amt

        active_days = [d for d in day_keys if income_by_day[d] > 0 or sales_by_day[d] > 0]
        ordered_marketers = sorted(
            marketer_buckets.values(),
            key=lambda item: item["marketer_earned"],
            reverse=True,
        )
        return JsonResponse(
            {
                "role": "partner",
                "labels": [day_label_map[d] for d in active_days],
                "income_series": [income_by_day[d] for d in active_days],
                "sales_series": [sales_by_day[d] for d in active_days],
                "active_days_count": len(active_days),
                "scenario_labels": list(scenario_totals.keys()),
                "scenario_values": list(scenario_totals.values()),
                "has_scenario_data": sum(scenario_totals.values()) > 0,
                "marketer_labels": [m["label"] for m in ordered_marketers],
                "marketer_values": [m["marketer_earned"] for m in ordered_marketers],
                "partner_team_values": [m["partner_earned"] for m in ordered_marketers],
                "marketer_meta": [
                    {
                        "name": m["name"],
                        "phone": m["phone"],
                        "code": m["code"],
                        "sales": m["sales"],
                    }
                    for m in ordered_marketers
                ],
                "has_team_data": len(ordered_marketers) > 0,
            }
        )

    rows = AffiliateCommission.objects.filter(
        marketer_user=request.user,
        created_at__gte=cutoff,
    )
    for r in rows:
        dt = _as_datetime(r.created_at).astimezone(tehran).date()
        amt = max(0, int(r.marketer_amount or 0))
        if dt in income_by_day:
            income_by_day[dt] += amt
            sales_by_day[dt] += 1

    active_days = [d for d in day_keys if income_by_day[d] > 0 or sales_by_day[d] > 0]
    return JsonResponse(
        {
            "role": "marketer",
            "labels": [day_label_map[d] for d in active_days],
            "income_series": [income_by_day[d] for d in active_days],
            "sales_series": [sales_by_day[d] for d in active_days],
            "active_days_count": len(active_days),
        }
    )


@login_required(login_url="accounts:login")
@require_POST
def affiliate_set_code(request):
    """ویرایش کد معرف اختصاصی توسط شریک تجاری (یا بازاریاب)."""
    ref = _get_affiliate_code(request.user)
    if ref is None:
        messages.error(request, "دسترسی غیرمجاز.")
        return redirect("direct:dashboard")

    new_code = (request.POST.get("code") or "").strip().upper()
    if not _CODE_RE.match(new_code):
        messages.error(request, "کد معرف باید بین ۳ تا ۴۰ کاراکتر و شامل حروف انگلیسی بزرگ، عدد، خط تیره یا زیرخط باشد.")
        return redirect("direct:affiliate_dashboard")

    if ReferralCode.objects.filter(code=new_code).exclude(pk=ref.pk).exists():
        messages.error(request, "این کد معرف قبلاً توسط کاربر دیگری ثبت شده است.")
        return redirect("direct:affiliate_dashboard")

    ref.code = new_code
    ref.save(update_fields=["code"])
    messages.success(request, f"کد معرف اختصاصی شما به «{new_code}» تغییر یافت.")
    return redirect("direct:affiliate_dashboard")


@login_required(login_url="accounts:login")
@require_POST
def affiliate_add_marketer(request):
    """اتصال یک کاربر وینجاب به‌عنوان بازاریاب زیرمجموعه توسط شریک تجاری."""
    ref = _get_affiliate_code(request.user)
    if ref is None or ref.role != ReferralCode.Role.PARTNER:
        messages.error(request, "فقط شریک تجاری می‌تواند بازاریاب زیرمجموعه اضافه کند.")
        return redirect("direct:affiliate_dashboard")

    phone = (request.POST.get("phone_number") or "").strip()
    code = (request.POST.get("code") or "").strip().upper()

    if not phone or not _CODE_RE.match(code):
        messages.error(request, "شماره موبایل معتبر و کد معرف (۳ تا ۴۰ کاراکتر انگلیسی/عدد) الزامی است.")
        return redirect("direct:affiliate_dashboard")

    User = get_user_model()
    target_user = User.objects.filter(phone_number=phone, is_active=True).first()
    if target_user is None:
        messages.error(request, f"کاربری با شماره {phone} در وینجاب یافت نشد؛ ابتدا باید در سایت ثبت‌نام کند.")
        return redirect("direct:affiliate_dashboard")

    if target_user.pk == request.user.pk:
        messages.error(request, "نمی‌توانید خودتان را به‌عنوان بازاریاب زیرمجموعه اضافه کنید.")
        return redirect("direct:affiliate_dashboard")

    existing = ReferralCode.objects.filter(owner=target_user).first()
    if existing and existing.role == ReferralCode.Role.PARTNER:
        messages.error(request, "این کاربر خودش شریک تجاری است.")
        return redirect("direct:affiliate_dashboard")
    if existing and existing.role == ReferralCode.Role.MARKETER and existing.parent_partner_id != request.user.pk:
        messages.error(request, "این کاربر قبلاً به شریک تجاری دیگری متصل است.")
        return redirect("direct:affiliate_dashboard")

    if ReferralCode.objects.filter(code=code).exclude(owner=target_user).exists():
        messages.error(request, "این کد معرف قبلاً استفاده شده است؛ کد دیگری انتخاب کنید.")
        return redirect("direct:affiliate_dashboard")

    if existing:
        existing.code = code
        existing.role = ReferralCode.Role.MARKETER
        existing.parent_partner = request.user
        existing.is_active = True
        existing.save(update_fields=["code", "role", "parent_partner", "is_active"])
    else:
        ReferralCode.objects.create(
            owner=target_user,
            code=code,
            role=ReferralCode.Role.MARKETER,
            parent_partner=request.user,
            is_active=True,
        )

    messages.success(request, f"بازاریاب {phone} با کد معرف «{code}» به تیم شما متصل شد.")
    return redirect("direct:affiliate_dashboard")


@login_required(login_url="accounts:login")
@require_POST
def affiliate_toggle_marketer(request, pk):
    """فعال یا غیرفعال کردن کد معرف یک بازاریاب زیرمجموعه توسط شریک تجاری."""
    ref = _get_affiliate_code(request.user)
    if ref is None or ref.role != ReferralCode.Role.PARTNER:
        messages.error(request, "دسترسی غیرمجاز.")
        return redirect("direct:affiliate_dashboard")

    sub_ref = get_object_or_404(
        ReferralCode,
        pk=pk,
        role=ReferralCode.Role.MARKETER,
        parent_partner=request.user,
    )
    sub_ref.is_active = not sub_ref.is_active
    sub_ref.save(update_fields=["is_active"])
    state = "فعال" if sub_ref.is_active else "غیرفعال"
    messages.info(request, f"کد معرف «{sub_ref.code}» {state} شد.")
    return redirect("direct:affiliate_dashboard")