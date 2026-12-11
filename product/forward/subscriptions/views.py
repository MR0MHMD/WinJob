"""ویوهای فروشگاه بسته‌های توکن، کد معرف ۵ رقمی، داشبورد بازاریابی وین فوروارد و پرداخت."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta

import jdatetime
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from core.models import Platform
from payment.models import Invoice, Wallet
from payment.services.forward_subscription_payment import (
    pay_forward_subscription_wallet,
    start_forward_subscription_gateway,
)
from payment.services.zarinpal_flow import prepare_gateway_bridge

from .forms import ForwardTokenPackageCheckoutForm
from .models import (
    ForwardAffiliateCommission,
    ForwardReferralCode,
    ForwardSubscriptionOrder,
    ForwardSubscriptionPlan,
    ForwardTokenTransaction,
)
from .services import (
    account_for,
    calculate_referral_bonus_tokens,
    cancel_pending_token_order,
    claim_free_gift_tokens,
    create_token_order_with_invoice,
    get_pricing_config,
    normalize_referral_code,
    update_forward_order_referral,
)

JALALI_MONTHS = [
    "", "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]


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


def _get_forward_platforms_map() -> dict:
    """واکشی دیکشنری هر ۵ پلتفرم وین‌فوروارد از دیتابیس."""
    qs = Platform.objects.filter(slug__in=["bale", "eitaa", "rubika", "telegram", "soroush"])
    return {p.slug: p for p in qs}


def _get_active_affiliate_code(user):
    """دریافت کد معرف فعال شریک تجاری یا بازاریاب زیرمجموعه وین فوروارد."""
    ref = ForwardReferralCode.objects.select_related("parent_partner").filter(
        owner=user,
        is_active=True,
        role__in=[ForwardReferralCode.Role.PARTNER, ForwardReferralCode.Role.MARKETER],
    ).first()
    return ref


@login_required
def plans_view(request):
    """صفحه فروشگاه بسته‌های توکن، دکمه دریافت ۳۵۰ توکن رایگان، کد معرف کاربر و تاریخچه تراکنش‌ها."""
    nav_platforms = _get_forward_platforms_map()
    account = account_for(request.user)
    pricing = get_pricing_config()

    gift_plan = ForwardSubscriptionPlan.objects.filter(is_active=True, is_trial=True).first()
    paid_packages = list(
        ForwardSubscriptionPlan.objects.filter(is_active=True, is_trial=False, tokens_amount__gt=0)
        .order_by("position", "tokens_amount")
    )
    for pkg in paid_packages:
        pkg.per_token_price = int(round(pkg.price_per_platform / max(1, pkg.tokens_amount)))

    tx_qs = ForwardTokenTransaction.objects.filter(user=request.user).order_by("-created_at", "-pk")
    paginator = Paginator(tx_qs, 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    recent_orders = ForwardSubscriptionOrder.objects.filter(user=request.user).select_related("plan", "referral")[:8]
    user_referral = ForwardReferralCode.objects.filter(owner=request.user, is_active=True).first()

    return render(
        request,
        "product/forward/subscriptions/plans.html",
        {
            "account": account,
            "pricing": pricing,
            "gift_plan": gift_plan,
            "paid_packages": paid_packages,
            "transactions": page_obj.object_list,
            "page_obj": page_obj,
            "is_paginated": page_obj.has_other_pages(),
            "recent_orders": recent_orders,
            "user_referral": user_referral,
            "nav_platforms": nav_platforms,
        },
    )


@login_required
@require_POST
def create_order_view(request):
    """دریافت هدیه ۳۵۰ توکنی یا ثبت سفارش خرید بسته توکن و هدایت به صفحه پرداخت."""
    form = ForwardTokenPackageCheckoutForm(request.POST)
    if not form.is_valid():
        messages.error(request, "بسته انتخاب‌شده معتبر نیست.")
        return redirect("forward_subscriptions:plans")

    plan = form.cleaned_data["plan_id"]
    try:
        if plan.is_trial:
            gift_amount = claim_free_gift_tokens(request.user, plan=plan)
            messages.success(
                request,
                f"🎁 {gift_amount:,} توکن رایگان با موفقیت به کیف توکن شما اضافه شد! (بدون تاریخ انقضا)",
            )
            return redirect("broadcast:dashboard")

        order, _invoice = create_token_order_with_invoice(request.user, plan)
        return redirect("forward_subscriptions:order_detail", order_id=order.pk)
    except ValidationError as exc:
        messages.error(request, exc.messages[0] if getattr(exc, "messages", None) else str(exc))
        return redirect("forward_subscriptions:plans")


@login_required
def order_detail_view(request, order_id):
    """نمایش فاکتور خرید بسته توکن، اعمال کد معرف ۵ رقمی (+۱۰٪ هدیه توکن) و پرداخت."""
    nav_platforms = _get_forward_platforms_map()
    order = get_object_or_404(
        ForwardSubscriptionOrder.objects.select_related("plan", "referral__owner"),
        pk=order_id,
        user=request.user,
    )
    invoice = Invoice.objects.filter(forward_subscription_order=order).first()
    wallet, _ = Wallet.objects.get_or_create(user=request.user)
    account = account_for(request.user)
    pending_gateway = (
        invoice.payments.filter(status="pending", authority__isnull=False)
        .exclude(authority="")
        .order_by("-pk")
        .first()
        if invoice
        else None
    )

    latest_payment = (
        invoice.payments.order_by("-pk").first()
        if invoice
        else None
    )
    tokens_qty = int(order.tokens_amount or (order.plan.tokens_amount if order.plan else 0))
    per_token_price = int(round(order.subtotal_amount / max(1, tokens_qty))) if tokens_qty else 0
    potential_buyer_gift, _ = calculate_referral_bonus_tokens(tokens_qty)
    active_buyer_gift = int(order.buyer_gift_tokens or 0) if order.referral_id else 0
    total_tokens_with_bonus = tokens_qty + active_buyer_gift
    new_token_balance = int(account.token_balance) + (
        total_tokens_with_bonus if order.status == ForwardSubscriptionOrder.Status.PENDING else 0
    )
    sandbox_mode = bool(
        getattr(settings, "IRANIAN_PAYMENT", {})
        .get("gateways", {})
        .get("zarinpal", {})
        .get("sandbox", False)
    )

    return render(
        request,
        "product/forward/subscriptions/order_detail.html",
        {
            "order": order,
            "invoice": invoice,
            "wallet": wallet,
            "account": account,
            "can_pay_wallet": bool(invoice and wallet.balance >= invoice.payable_amount),
            "pending_gateway": pending_gateway,
            "latest_payment": latest_payment,
            "per_token_price": per_token_price,
            "potential_buyer_gift": potential_buyer_gift,
            "active_buyer_gift": active_buyer_gift,
            "total_tokens_with_bonus": total_tokens_with_bonus,
            "new_token_balance": new_token_balance,
            "sandbox": sandbox_mode,
            "nav_platforms": nav_platforms,
        },
    )


@login_required
@require_POST
def apply_referral_view(request, order_id):
    """اعمال کد معرف ۵ رقمی روی سفارش در انتظار پرداخت وین فوروارد (+۱۰٪ توکن هدیه خریدار)."""
    order = get_object_or_404(
        ForwardSubscriptionOrder,
        pk=order_id,
        user=request.user,
        status=ForwardSubscriptionOrder.Status.PENDING,
    )
    is_json = "application/json" in (request.content_type or "") or request.headers.get("X-Requested-With") == "XMLHttpRequest"
    if "application/json" in (request.content_type or ""):
        try:
            body = json.loads(request.body or "{}")
            raw_code = body.get("code") or ""
        except (json.JSONDecodeError, AttributeError):
            return JsonResponse({"success": False, "message": "درخواست نامعتبر است."}, status=400)
    else:
        raw_code = request.POST.get("referral_code") or request.POST.get("code") or ""

    try:
        order = update_forward_order_referral(order, request.user, raw_code)
        msg = (
            f"کد معرف «{order.referral.code}» با موفقیت اعمال شد! "
            f"+{order.buyer_gift_tokens:,} توکن هدیه (۱۰٪) پس از پرداخت به کیف توکن شما اضافه می‌شود."
        )
        if is_json:
            return JsonResponse({
                "success": True,
                "message": msg,
                "referral_code": order.referral.code,
                "buyer_gift_tokens": order.buyer_gift_tokens,
            })
        messages.success(request, msg)
    except ValidationError as exc:
        err = exc.messages[0] if getattr(exc, "messages", None) else str(exc)
        if is_json:
            return JsonResponse({"success": False, "message": err}, status=400)
        messages.error(request, err)

    return redirect("forward_subscriptions:order_detail", order_id=order.pk)


@login_required
@require_POST
def remove_referral_view(request, order_id):
    """حذف کد معرف از سفارش در انتظار پرداخت وین فوروارد."""
    order = get_object_or_404(
        ForwardSubscriptionOrder,
        pk=order_id,
        user=request.user,
        status=ForwardSubscriptionOrder.Status.PENDING,
    )
    is_json = "application/json" in (request.content_type or "") or request.headers.get("X-Requested-With") == "XMLHttpRequest"
    try:
        update_forward_order_referral(order, request.user, "")
        if is_json:
            return JsonResponse({"success": True, "message": "کد معرف از سفارش حذف شد."})
        messages.info(request, "کد معرف از این سفارش حذف شد.")
    except ValidationError as exc:
        err = exc.messages[0] if getattr(exc, "messages", None) else str(exc)
        if is_json:
            return JsonResponse({"success": False, "message": err}, status=400)
        messages.error(request, err)

    return redirect("forward_subscriptions:order_detail", order_id=order.pk)


@login_required
@require_POST
def pay_wallet_view(request, order_id):
    """پرداخت آنی بسته توکن از کیف پول و شارژ فوری توکن‌ها + هدیه کد معرف."""
    order = get_object_or_404(ForwardSubscriptionOrder, pk=order_id, user=request.user)
    try:
        order = pay_forward_subscription_wallet(order, request.user)
        order.refresh_from_db()
        if order.buyer_gift_tokens > 0:
            messages.success(
                request,
                f"✅ {order.tokens_amount:,} توکن + {order.buyer_gift_tokens:,} توکن هدیه کد معرف با موفقیت به کیف توکن شما اضافه شد!",
            )
        else:
            messages.success(
                request,
                f"✅ {order.tokens_amount:,} توکن با موفقیت به کیف توکن وین‌فوروارد شما اضافه شد!",
            )
    except ValidationError as exc:
        messages.error(request, exc.messages[0] if getattr(exc, "messages", None) else str(exc))
    return redirect("forward_subscriptions:order_detail", order_id=order.pk)


@login_required
@require_POST
def pay_gateway_view(request, order_id):
    """شروع پرداخت آنلاین بسته توکن از طریق درگاه زرین‌پال."""
    order = get_object_or_404(ForwardSubscriptionOrder, pk=order_id, user=request.user)
    try:
        gateway_url = start_forward_subscription_gateway(order, request.user)
        redirect_url = prepare_gateway_bridge(request, gateway_url)
        return redirect(redirect_url)
    except ValidationError as exc:
        messages.error(request, exc.messages[0] if getattr(exc, "messages", None) else str(exc))
    except Exception:
        messages.error(request, "در حال حاضر اتصال به درگاه زرین‌پال برقرار نشد. لطفاً بعداً تلاش کنید.")
    return redirect("forward_subscriptions:order_detail", order_id=order.pk)


@login_required
@require_POST
def cancel_order_view(request, order_id):
    """لغو سفارش پرداخت‌نشده خرید بسته توکن و بازگشت به فروشگاه توکن."""
    order = get_object_or_404(ForwardSubscriptionOrder, pk=order_id, user=request.user)
    try:
        cancel_pending_token_order(order, request.user)
        messages.info(request, f"سفارش #{order.pk} با موفقیت لغو شد.")
        return redirect("forward_subscriptions:plans")
    except ValidationError as exc:
        messages.error(request, exc.messages[0] if getattr(exc, "messages", None) else str(exc))
        return redirect("forward_subscriptions:order_detail", order_id=order.pk)


# ==============================================================================
# داشبورد بازاریابی و شریک تجاری وین فوروارد
# ==============================================================================
@login_required
def affiliate_dashboard_view(request):
    """پنل اختصاصی شریک تجاری و بازاریاب زیرمجموعه وین فوروارد با نمودارها، پورسانت‌ها و مدیریت تیم."""
    referral = _get_active_affiliate_code(request.user)
    if referral is None:
        messages.info(request, "پنل بازاریابی وین فوروارد ویژه شرکای تجاری و بازاریابان فعال است.")
        return redirect("forward_subscriptions:plans")

    nav_platforms = _get_forward_platforms_map()
    is_partner = referral.role == ForwardReferralCode.Role.PARTNER
    wallet, _ = Wallet.objects.get_or_create(user=request.user)

    if is_partner:
        qs = ForwardAffiliateCommission.objects.filter(partner_user=request.user).select_related(
            "order__user", "order__plan", "marketer_user"
        )
        total_income = int(qs.aggregate(s=Sum("partner_amount"))["s"] or 0)
        total_sales = qs.count()
        direct_income = int(
            qs.filter(scenario=ForwardAffiliateCommission.Scenario.PARTNER_DIRECT).aggregate(s=Sum("partner_amount"))["s"] or 0
        )
        team_override_income = int(
            qs.filter(scenario=ForwardAffiliateCommission.Scenario.MARKETER_SUB).aggregate(s=Sum("partner_amount"))["s"] or 0
        )
        renewal_network_income = int(
            qs.filter(
                scenario__in=[
                    ForwardAffiliateCommission.Scenario.LIFETIME_RENEWAL,
                    ForwardAffiliateCommission.Scenario.CUSTOMER_FROM_NETWORK,
                ]
            ).aggregate(s=Sum("partner_amount"))["s"] or 0
        )

        sub_marketers = list(
            ForwardReferralCode.objects.select_related("owner")
            .filter(parent_partner=request.user, role=ForwardReferralCode.Role.MARKETER)
            .order_by("-pk")
        )
        marketer_stats = []
        for mref in sub_marketers:
            m_agg = qs.filter(marketer_user=mref.owner).aggregate(
                sales=Count("id"),
                m_inc=Sum("marketer_amount"),
                p_inc=Sum("partner_amount"),
            )
            marketer_stats.append({
                "ref": mref,
                "owner": mref.owner,
                "sales": int(m_agg["sales"] or 0),
                "marketer_income": int(m_agg["m_inc"] or 0),
                "partner_income": int(m_agg["p_inc"] or 0),
            })
        commissions = list(qs.order_by("-pk")[:50])
    else:
        qs = ForwardAffiliateCommission.objects.filter(marketer_user=request.user).select_related(
            "order__user", "order__plan", "partner_user"
        )
        total_income = int(qs.aggregate(s=Sum("marketer_amount"))["s"] or 0)
        total_sales = qs.count()
        direct_income = total_income
        team_override_income = 0
        renewal_network_income = 0
        marketer_stats = []
        commissions = list(qs.order_by("-pk")[:50])

    return render(
        request,
        "product/forward/subscriptions/affiliate_dashboard.html",
        {
            "referral": referral,
            "is_partner": is_partner,
            "wallet_balance": int(wallet.balance or 0),
            "total_income": total_income,
            "total_sales": total_sales,
            "direct_income": direct_income,
            "team_override_income": team_override_income,
            "renewal_network_income": renewal_network_income,
            "marketer_stats": marketer_stats,
            "commissions": commissions,
            "nav_platforms": nav_platforms,
        },
    )


@login_required
@require_GET
def affiliate_chart_api(request):
    """API نمودارهای داشبورد بازاریابی وین فوروارد (فقط روزهای دارای درآمد در ۳۰ روز اخیر، بدون محور منفی)."""
    referral = _get_active_affiliate_code(request.user)
    if referral is None:
        return JsonResponse({"error": "forbidden"}, status=403)

    is_partner = referral.role == ForwardReferralCode.Role.PARTNER
    cutoff_30d = timezone.now() - timedelta(days=30)

    if is_partner:
        rows = list(
            ForwardAffiliateCommission.objects.filter(
                partner_user=request.user,
                created_at__gte=cutoff_30d,
            ).select_related("marketer_user")
        )
    else:
        rows = list(
            ForwardAffiliateCommission.objects.filter(
                marketer_user=request.user,
                created_at__gte=cutoff_30d,
            )
        )

    daily_map = defaultdict(int)
    scenario_totals = {"direct": 0, "team": 0, "renewal": 0}
    team_map = defaultdict(lambda: {"name": "", "marketer": 0, "partner": 0})

    for r in rows:
        amount = int(r.partner_amount or 0) if is_partner else int(r.marketer_amount or 0)
        if amount <= 0:
            continue
        jdt = _to_jalali_dt(r.created_at)
        if jdt:
            daily_map[(jdt.year, jdt.month, jdt.day)] += amount

        if is_partner:
            if r.scenario == ForwardAffiliateCommission.Scenario.PARTNER_DIRECT:
                scenario_totals["direct"] += amount
            elif r.scenario == ForwardAffiliateCommission.Scenario.MARKETER_SUB:
                scenario_totals["team"] += amount
                if r.marketer_user_id:
                    mu = r.marketer_user
                    team_map[mu.pk]["name"] = mu.nickname or mu.phone_number
                    team_map[mu.pk]["marketer"] += int(r.marketer_amount or 0)
                    team_map[mu.pk]["partner"] += amount
            else:
                scenario_totals["renewal"] += amount

    active_days = sorted(k for k, v in daily_map.items() if v > 0)
    trend_labels = [f"{d[2]} {JALALI_MONTHS[d[1]]}" for d in active_days]
    trend_values = [daily_map[d] for d in active_days]

    team_rows = sorted(team_map.values(), key=lambda x: x["marketer"] + x["partner"], reverse=True)

    return JsonResponse({
        "trend": {
            "labels": trend_labels,
            "values": trend_values,
        },
        "scenarios": {
            "labels": ["فروش مستقیم (۵۰٪)", "سهم تیم بازاریاب (۲۰٪)", "تمدید و نسل ۱ (۲۰٪)"],
            "values": [
                scenario_totals["direct"],
                scenario_totals["team"],
                scenario_totals["renewal"],
            ],
        },
        "team": {
            "labels": [row["name"] for row in team_rows],
            "marketer_values": [row["marketer"] for row in team_rows],
            "partner_values": [row["partner"] for row in team_rows],
        },
    })


@login_required
@require_POST
def affiliate_add_marketer_view(request):
    """افزودن بازاریاب زیرمجموعه توسط شریک تجاری وین فوروارد (فقط با شماره موبایل؛ کد ۵ رقمی خودکار ساخته می‌شود)."""
    partner_ref = ForwardReferralCode.objects.filter(
        owner=request.user,
        role=ForwardReferralCode.Role.PARTNER,
        is_active=True,
    ).first()
    if not partner_ref:
        messages.error(request, "فقط شرکای تجاری فعال وین فوروارد می‌توانند بازاریاب زیرمجموعه اضافه کنند.")
        return redirect("forward_subscriptions:affiliate_dashboard")

    raw_phone = normalize_referral_code(request.POST.get("phone_number") or "")
    User = get_user_model()
    target_user = User.objects.filter(phone_number=raw_phone).first()
    if not target_user:
        messages.error(request, "کاربری با این شماره موبایل در وینجاب ثبت‌نام نکرده است.")
        return redirect("forward_subscriptions:affiliate_dashboard")
    if target_user.pk == request.user.pk:
        messages.error(request, "نمی‌توانید خودتان را به‌عنوان بازاریاب زیرمجموعه اضافه کنید.")
        return redirect("forward_subscriptions:affiliate_dashboard")

    existing = ForwardReferralCode.objects.filter(owner=target_user).first()
    if existing:
        if existing.role == ForwardReferralCode.Role.PARTNER:
            messages.error(request, "این کاربر خودش شریک تجاری وین فوروارد است و نمی‌تواند زیرمجموعه شود.")
            return redirect("forward_subscriptions:affiliate_dashboard")
        if existing.role == ForwardReferralCode.Role.MARKETER and existing.parent_partner_id != request.user.pk:
            messages.error(request, "این کاربر قبلاً به‌عنوان بازاریاب زیرمجموعه شریک تجاری دیگری ثبت شده است.")
            return redirect("forward_subscriptions:affiliate_dashboard")
        existing.role = ForwardReferralCode.Role.MARKETER
        existing.parent_partner = request.user
        existing.is_active = True
        existing.save()
        messages.success(
            request,
            f"بازاریاب «{target_user.nickname or target_user.phone_number}» با کد معرف ۵ رقمی {existing.code} به تیم شما متصل شد.",
        )
    else:
        created = ForwardReferralCode.objects.create(
            owner=target_user,
            role=ForwardReferralCode.Role.MARKETER,
            parent_partner=request.user,
            is_active=True,
        )
        messages.success(
            request,
            f"بازاریاب «{target_user.nickname or target_user.phone_number}» با کد معرف خودکار {created.code} به تیم شما اضافه شد.",
        )

    return redirect("forward_subscriptions:affiliate_dashboard")


@login_required
@require_POST
def affiliate_toggle_marketer_view(request, pk):
    """فعال یا غیرفعال کردن کد معرف بازاریاب زیرمجموعه توسط شریک تجاری."""
    partner_ref = ForwardReferralCode.objects.filter(
        owner=request.user,
        role=ForwardReferralCode.Role.PARTNER,
        is_active=True,
    ).first()
    if not partner_ref:
        messages.error(request, "دسترسی مجاز نیست.")
        return redirect("forward_subscriptions:affiliate_dashboard")

    mref = get_object_or_404(
        ForwardReferralCode,
        pk=pk,
        parent_partner=request.user,
        role=ForwardReferralCode.Role.MARKETER,
    )
    mref.is_active = not mref.is_active
    mref.save(update_fields=["is_active"])
    state_label = "فعال" if mref.is_active else "غیرفعال"
    messages.success(request, f"کد معرف {mref.code} ({mref.owner.nickname or mref.owner.phone_number}) {state_label} شد.")
    return redirect("forward_subscriptions:affiliate_dashboard")
