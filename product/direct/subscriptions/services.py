"""قواعد دورهٔ رایگان، قیمت‌گذاری فالوورمحور (اقتصادی و حرفه‌ای)، تمدید، ارتقا/افزودن پیج و کد معرف ۳ سطحی."""

from __future__ import annotations

from datetime import timedelta, datetime
from decimal import Decimal, ROUND_HALF_UP
from math import ceil
import secrets
import string
from typing import Any, Optional

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from payment import constants
from product.direct.constants import TRIAL_DURATION_DAYS
from product.direct.subscriptions.models import (
    SubscriptionPlan,
    SubscriptionOffer,
    SubscriptionAccount,
    SubscriptionOrder,
    UserSubscription,
    ReferralCode,
    ReferralRedemption,
    SubscriptionGift,
)

FEATURES = ("smart_comments", "smart_direct", "showcases", "forms")


def _as_datetime(value):
    """تاریخ شمسی را به میلادی aware تبدیل می‌کند."""
    if hasattr(value, "togregorian"):
        value = value.togregorian()
    if timezone.is_naive(value):
        value = timezone.make_aware(value)
    return value


as_datetime = _as_datetime


def money(value) -> int:
    """مبلغ را یک‌بار با گردکردن نیم‌به‌بالا به تومان صحیح تبدیل می‌کند."""
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def account_for(user) -> SubscriptionAccount:
    """حساب اشتراک را بدون فعال‌سازی خودکار رایگان ایجاد می‌کند."""
    return SubscriptionAccount.objects.get_or_create(user=user)[0]


def current_period(user, now=None) -> Optional[UserSubscription]:
    """بازهٔ فعال را در زمان درخواست، مستقل از کار زمان‌بندی‌شده پیدا می‌کند."""
    now = now or timezone.now()
    account = SubscriptionAccount.objects.filter(user=user).first()
    if not account:
        return None
    return (
        account.periods.filter(starts_at__lte=now, ends_at__gt=now, is_superseded=False)
        .select_related("offer__plan")
        .first()
    )


def remaining_periods(account: SubscriptionAccount, now=None) -> list[UserSubscription]:
    """دوره‌های فعلی و رزروشده را با ترتیب ثابت می‌خواند."""
    return list(
        account.periods.filter(ends_at__gt=now or timezone.now(), is_superseded=False)
        .select_related("offer__plan")
        .order_by("starts_at", "pk")
    )


def period_page_quotas(period: Optional[UserSubscription]) -> dict[str, int]:
    """ظرفیت دقیق پیج‌های اقتصادی، حرفه‌ای و کل را از یک بازه اشتراک استخراج می‌کند."""
    if period is None:
        return {"economy_pages": 0, "pro_pages": 0, "max_pages": 0, "is_trial": False}
    caps = period.capabilities or {}
    is_trial = period.kind == UserSubscription.Kind.TRIAL
    if "economy_pages" in caps or "pro_pages" in caps:
        eco = int(caps.get("economy_pages") or 0)
        pro = int(caps.get("pro_pages") or 0)
        total = max(eco + pro, int(caps.get("max_pages") or 0))
    else:
        total = int(caps.get("max_pages") or 1)
        level = int(caps.get("level") or 1)
        if level >= 2:
            eco, pro = 0, total
        else:
            eco, pro = total, 0
    return {
        "economy_pages": eco,
        "pro_pages": pro,
        "max_pages": total,
        "is_trial": is_trial,
    }


def tier_monthly_cost(count: int, unit_price: Decimal) -> Decimal:
    """
    نرخ پلکانی هر دسته پیج در ماه:
    - پیج اول: ۱۰۰٪
    - پیج دوم: ۸۰٪
    - پیج سوم: ۶۵٪
    - پیج چهارم به بعد: ۵۰٪
    """
    n = max(0, int(count or 0))
    if n <= 0:
        return Decimal(0)
    mults = constants.WINDIRECT_TIER_MULTIPLIERS
    total = Decimal(0)
    for idx in range(n):
        ratio = mults[idx] if idx < len(mults) else mults[-1]
        total += unit_price * ratio
    return total


def calculate_bundle_price(
    economy_pages: int,
    pro_pages: int,
    duration_days: int,
) -> dict[str, Any]:
    """
    فرمول دقیق قیمت‌گذاری سبد پویا وین دایرکت (پلکانی):
    - اقتصادی (<= 30,000 فالوور): پایه 499,000 | پیج ۱: 100% · پیج ۲: 80% · پیج ۳: 65% · پیج ۴+: 50%
    - حرفه‌ای (> 30,000 فالوور): پایه 1,390,000 | پیج ۱: 100% · پیج ۲: 80% · پیج ۳: 65% · پیج ۴+: 50%
    - ماهانه (30 روز): M=1, D=0% | سه‌ماهه (90 روز): M=3, D=7% | سالانه (365 روز): M=12, D=10%
    """
    eco = int(economy_pages or 0)
    pro = int(pro_pages or 0)
    days = int(duration_days)

    if eco < 0 or pro < 0 or (eco + pro) < 1:
        raise ValidationError("باید حداقل یک پیج (اقتصادی یا حرفه‌ای) انتخاب کنید.")
    if eco + pro > 100:
        raise ValidationError("حداکثر ۱۰۰ پیج در هر سفارش مجاز است.")
    if days not in constants.WINDIRECT_DURATION_MONTHS:
        raise ValidationError("مدت اشتراک باید یک‌ماهه (۳۰ روز)، سه‌ماهه (۹۰ روز) یا یک‌ساله (۳۶۵ روز) باشد.")

    p_l = Decimal(constants.WINDIRECT_ECONOMY_MONTHLY_PRICE)
    p_h = Decimal(constants.WINDIRECT_PRO_MONTHLY_PRICE)
    months = int(constants.WINDIRECT_DURATION_MONTHS[days])
    discount_rate = Decimal(str(constants.WINDIRECT_DURATION_DISCOUNTS[days]))
    keep_ratio = Decimal(1) - discount_rate

    # قیمت پایه واقعی (بدون هیچ تخفیف پلکانی یا دوره‌ای)
    eco_gross = money(p_l * Decimal(eco) * Decimal(months)) if eco > 0 else 0
    pro_gross = money(p_h * Decimal(pro) * Decimal(months)) if pro > 0 else 0

    # قیمت پس از تخفیف پلکانی ماهانه
    c_l = tier_monthly_cost(eco, p_l)
    c_h = tier_monthly_cost(pro, p_h)
    monthly_total = c_l + c_h

    eco_after_tier = money(c_l * Decimal(months)) if eco > 0 else 0
    pro_after_tier = money(c_h * Decimal(months)) if pro > 0 else 0
    subtotal = eco_after_tier + pro_after_tier

    # قیمت نهایی هر دسته پس از تخفیف پلکانی + تخفیف دوره‌ای
    eco_net = money(c_l * Decimal(months) * keep_ratio) if eco > 0 else 0
    pro_net = money(c_h * Decimal(months) * keep_ratio) if pro > 0 else 0
    final_price = eco_net + pro_net

    eco_discount = max(0, eco_gross - eco_net)
    pro_discount = max(0, pro_gross - pro_net)
    gross_total = eco_gross + pro_gross
    tier_discount_amount = max(0, gross_total - subtotal)
    period_discount_amount = max(0, subtotal - final_price)
    total_discount = max(0, gross_total - final_price)

    return {
        "economy_pages": eco,
        "pro_pages": pro,
        "total_pages": eco + pro,
        "duration_days": days,
        "months": months,
        "economy_monthly": money(c_l),
        "pro_monthly": money(c_h),
        "monthly_total": money(monthly_total),
        "economy_gross": eco_gross,
        "pro_gross": pro_gross,
        "economy_net": eco_net,
        "pro_net": pro_net,
        "economy_discount": eco_discount,
        "pro_discount": pro_discount,
        "gross_total": gross_total,
        "subtotal": subtotal,
        "tier_discount_amount": tier_discount_amount,
        "period_discount_rate": float(discount_rate),
        "period_discount_percent": int(discount_rate * 100),
        "period_discount_amount": period_discount_amount,
        "total_discount": total_discount,
        "final_price": final_price,
    }


def _bundle_plan_name(economy_pages: int, pro_pages: int) -> str:
    parts = []
    if economy_pages > 0:
        parts.append(f"{economy_pages} پیج اقتصادی")
    if pro_pages > 0:
        parts.append(f"{pro_pages} پیج حرفه‌ای")
    return " + ".join(parts) if parts else "اشتراک وین دایرکت"


def _bundle_capabilities(economy_pages: int, pro_pages: int) -> dict[str, Any]:
    return {
        "smart_comments": True,
        "smart_direct": True,
        "showcases": True,
        "forms": True,
        "economy_pages": int(economy_pages),
        "pro_pages": int(pro_pages),
        "max_pages": int(economy_pages) + int(pro_pages),
        "level": 2 if pro_pages > 0 else 1,
    }


def get_canonical_bundle_offer(duration_days: int) -> SubscriptionOffer:
    """آفر مرجع سبد پویا برای مدت انتخاب‌شده را برمی‌گرداند (در صورت نبود می‌سازد)."""
    plan, _ = SubscriptionPlan.objects.get_or_create(
        code="windirect-bundle",
        defaults={
            "name": "اشتراک پویا وین دایرکت",
            "level": 1,
            "is_trial": False,
            "smart_comments": True,
            "smart_direct": True,
            "showcases": True,
            "forms": True,
            "max_pages": 1,
            "is_active": True,
            "is_featured": True,
            "position": 1,
        },
    )
    default_price = calculate_bundle_price(1, 0, duration_days)["final_price"]
    offer, _ = SubscriptionOffer.objects.get_or_create(
        plan=plan,
        duration_days=duration_days,
        defaults={"price": default_price, "is_active": True},
    )
    return offer


def _get_live_api_daily_unit_price() -> int:
    """قیمت روزانه هر پیج در BoxAPI را به‌صورت پویا می‌خواند (با fallback امن)."""
    from django.conf import settings as dj_settings

    if not getattr(dj_settings, "BOXAPI_WALLET_TOKEN", "").strip():
        return int(constants.WINDIRECT_DEFAULT_API_DAILY_COST)
    try:
        from product.direct.common.boxapi import get_page_limit

        res = get_page_limit()
        if res.get("ok"):
            val = int((res.get("data") or {}).get("daily_unit_price") or 0)
            if val > 0:
                return val
    except Exception:
        pass
    return int(constants.WINDIRECT_DEFAULT_API_DAILY_COST)


def _append_period(
    account,
    offer,
    caps,
    name,
    days,
    kind,
    order=None,
    credit_daily=0,
    now=None,
    reference_days=None,
):
    """دسترسی جدید را بعد از آخرین دورهٔ موجود اضافه می‌کند."""
    now = now or timezone.now()
    periods = remaining_periods(account, now)
    start = max(now, as_datetime(periods[-1].ends_at)) if periods else now
    return UserSubscription.objects.create(
        account=account,
        offer=offer,
        order=order,
        kind=kind,
        starts_at=start,
        ends_at=start + timedelta(days=days),
        capabilities=caps,
        plan_name=name,
        duration_days=reference_days or offer.duration_days,
        credit_daily=credit_daily,
    )


@transaction.atomic
def activate_trial(user, offer):
    """فقط با درخواست کاربر یک دورهٔ رایگان ۷ روزه قابل عرضه را فعال می‌کند."""
    account_for(user)
    account = SubscriptionAccount.objects.select_for_update().get(user=user)
    offer = SubscriptionOffer.objects.select_related("plan").get(pk=offer.pk)
    if (
        not offer.is_active
        or not offer.plan.is_active
        or not offer.plan.is_trial
        or offer.price != 0
        or offer.duration_days != TRIAL_DURATION_DAYS
    ):
        raise ValidationError("این دورهٔ رایگان قابل فعال‌سازی نیست.")
    if account.trial_used_at or account.first_paid_at:
        raise ValidationError(
            "دورهٔ رایگان فقط یک بار و پیش از اولین خرید پولی قابل فعال‌سازی است."
        )
    caps = {
        "smart_comments": True,
        "smart_direct": True,
        "showcases": True,
        "forms": True,
        "economy_pages": 1,
        "pro_pages": 1,
        "max_pages": 1,
        "level": 2,
    }
    period = _append_period(
        account, offer, caps, offer.plan.name, TRIAL_DURATION_DAYS, "trial"
    )
    account.trial_used_at = timezone.now()
    account.revision += 1
    account.save(update_fields=["trial_used_at", "revision"])
    return period


def validate_referral_code(user, raw_code: str) -> Optional[ReferralCode]:
    """
    کد معرف را اعتبارسنجی می‌کند:
    - باید فعال باشد.
    - کاربر نمی‌تواند کد خودش را وارد کند.
    - بازاریاب زیرمجموعه نمی‌تواند کد شریک تجاری بالادستی خودش را بزند.
    - هر کاربر از هر کد معرف فقط یک‌بار می‌تواند استفاده کند.
    """
    code = (raw_code or "").strip().upper()
    if not code:
        return None
    referral = (
        ReferralCode.objects.select_related("owner", "parent_partner")
        .filter(code=code, is_active=True)
        .first()
    )
    if referral is None:
        raise ValidationError("کد معرف واردشده معتبر یا فعال نیست.")
    if referral.owner_id == user.pk:
        raise ValidationError("نمی‌توانید از کد معرف خودتان استفاده کنید.")
    own_ref = getattr(user, "windirect_referral_code", None)
    if (
        own_ref
        and own_ref.role == ReferralCode.Role.MARKETER
        and own_ref.parent_partner_id == referral.owner_id
    ):
        raise ValidationError("استفاده از کد معرف شریک تجاری بالادستی خودتان مجاز نیست.")
    if ReferralRedemption.objects.filter(buyer=user, referral=referral).exists():
        raise ValidationError("شما قبلاً یک‌بار از این کد معرف استفاده کرده‌اید؛ برای خرید جدید می‌توانید کد معرف دیگری وارد کنید.")
    return referral


def ensure_customer_referral_code(user) -> ReferralCode:
    """پس از اولین خرید موفق مشتری، در صورت نبود کد معرف، یک کد اختصاصی خودکار می‌سازد."""
    existing = ReferralCode.objects.filter(owner=user).first()
    if existing:
        return existing
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(12):
        suffix = "".join(secrets.choice(alphabet) for _ in range(4))
        candidate = f"WD{user.pk}{suffix}"
        if not ReferralCode.objects.filter(code=candidate).exists():
            return ReferralCode.objects.create(
                owner=user,
                code=candidate,
                role=ReferralCode.Role.CUSTOMER,
                is_active=True,
            )
    return ReferralCode.objects.create(
        owner=user,
        code=f"WD{user.pk}{secrets.token_hex(3).upper()}",
        role=ReferralCode.Role.CUSTOMER,
        is_active=True,
    )


def _calculate_bundle_upgrade_rows(paid_periods, target_eco: int, target_pro: int, now):
    """
    مابه‌التفاوت روزانهٔ دقیق برای ارتقا یا افزودن پیج در میانهٔ دورهٔ فعال:
    برای هر دورهٔ باقی‌مانده، قیمت سبد مقصد با همان `period.duration_days` محاسبه شده
    و اختلاف نرخ روزانه ضربدر روزهای باقی‌مانده می‌شود.
    """
    base_dec = Decimal(0)
    upgrades = []
    added_pages_days = Decimal(0)

    for period in paid_periods:
        cur_q = period_page_quotas(period)
        if target_eco < cur_q["economy_pages"] or target_pro < cur_q["pro_pages"]:
            # بررسی اینکه آیا تبدیل اقتصادی به حرفه‌ای است (کاهش اقتصادی مجاز است فقط اگر حرفه‌ای اضافه شود و کل پیج‌ها کم نشود)
            if (target_eco + target_pro) < cur_q["max_pages"] or target_pro < cur_q["pro_pages"]:
                raise ValidationError(
                    "در میانهٔ دوره فعال نمی‌توانید ظرفیت پیج‌ها را کاهش دهید یا از حرفه‌ای به اقتصادی تنزل دهید."
                )

        target_bundle = calculate_bundle_price(target_eco, target_pro, period.duration_days)
        target_offer = get_canonical_bundle_offer(period.duration_days)
        start = max(now, as_datetime(period.starts_at))
        remaining = Decimal(
            str((as_datetime(period.ends_at) - start).total_seconds())
        ) / Decimal(86400)
        target_daily = Decimal(target_bundle["final_price"]) / Decimal(period.duration_days)
        credit = Decimal(period.credit_daily)
        difference = max(target_daily - credit, Decimal(0)) * remaining
        base_dec += difference

        delta_pages = max(0, (target_eco + target_pro) - cur_q["max_pages"])
        added_pages_days += Decimal(delta_pages) * remaining

        upgrades.append(
            {
                "period_id": period.pk,
                "offer_id": target_offer.pk,
                "daily": str(target_daily),
                "days": str(remaining),
                "credit_daily": str(credit),
                "cost": str(difference),
            }
        )
    return money(base_dec), upgrades, added_pages_days


def _build_bundle_quote(
    account: SubscriptionAccount,
    economy_pages: int,
    pro_pages: int,
    duration_days: int,
    kind: str,
    referral: Optional[ReferralCode] = None,
    now=None,
) -> dict[str, Any]:
    """قیمت قطعی سبد پویا، ارتقای میان‌دوره، جریمه عدم تطابق فالوور و هزینه برآوردی API را می‌سازد."""
    now = now or timezone.now()
    bundle = calculate_bundle_price(economy_pages, pro_pages, duration_days)
    periods = remaining_periods(account, now)
    paid = [p for p in periods if p.kind != "trial"]

    upgrades = []
    upgrade_cost = 0
    renew_cost = 0
    mismatch_penalty = 0
    daily_api_unit = _get_live_api_daily_unit_price()
    api_cost_estimate = 0

    if kind == "upgrade":
        if not paid:
            raise ValidationError("برای ارتقا یا افزودن پیج باید یک اشتراک پولی فعال داشته باشید.")
        cur_q = period_page_quotas(paid[-1])
        if (
            economy_pages == cur_q["economy_pages"]
            and pro_pages == cur_q["pro_pages"]
        ):
            raise ValidationError("ظرفیت انتخابی با اشتراک فعلی شما یکسان است؛ برای تمدید از حالت تمدید استفاده کنید.")
        upgrade_cost, upgrades, added_pages_days = _calculate_bundle_upgrade_rows(
            paid, economy_pages, pro_pages, now
        )
        # اگر کاربر جریمه عدم تطابق فالوور داشته و اکنون ظرفیت حرفه‌ای اضافه می‌کند، ۲۰٬۰۰۰ تومان اعمال شود
        if account.pending_mismatch_penalty > 0 and pro_pages > cur_q["pro_pages"]:
            mismatch_penalty = int(account.pending_mismatch_penalty)
        base = upgrade_cost + mismatch_penalty
        api_cost_estimate = money(added_pages_days * Decimal(daily_api_unit))

    elif kind == "upgrade_renew":
        if not paid:
            raise ValidationError("برای ارتقا و تمدید باید یک اشتراک پولی فعال داشته باشید.")
        cur_q = period_page_quotas(paid[-1])
        upgrade_cost, upgrades, added_pages_days = _calculate_bundle_upgrade_rows(
            paid, economy_pages, pro_pages, now
        )
        if account.pending_mismatch_penalty > 0 and pro_pages > cur_q["pro_pages"]:
            mismatch_penalty = int(account.pending_mismatch_penalty)
        renew_cost = bundle["final_price"]
        base = upgrade_cost + renew_cost + mismatch_penalty
        api_cost_estimate = money(
            (added_pages_days + Decimal(bundle["total_pages"] * duration_days))
            * Decimal(daily_api_unit)
        )

    elif kind == "purchase":
        if paid:
            cur_q = period_page_quotas(paid[-1])
            if (economy_pages + pro_pages) < cur_q["max_pages"] or pro_pages < cur_q["pro_pages"]:
                raise ValidationError(
                    "تا پایان اشتراک فعلی امکان کاهش تعداد پیج یا تنزل از حرفه‌ای به اقتصادی وجود ندارد."
                )
            if economy_pages != cur_q["economy_pages"] or pro_pages != cur_q["pro_pages"]:
                raise ValidationError(
                    "برای تغییر تعداد پیج‌ها در طول اشتراک فعال، از گزینهٔ «ارتقا / افزودن پیج» یا «ارتقا و تمدید» استفاده کنید."
                )
        renew_cost = bundle["final_price"]
        if account.pending_mismatch_penalty > 0 and pro_pages > 0:
            mismatch_penalty = int(account.pending_mismatch_penalty)
        base = renew_cost + mismatch_penalty
        api_cost_estimate = bundle["total_pages"] * duration_days * daily_api_unit
    else:
        raise ValidationError("نوع سفارش نامعتبر است.")

    if base <= 0:
        raise ValidationError("مبلغ سفارش باید مثبت باشد.")

    # ساخت ردیف‌های تفکیک‌شده فاکتور (ردیف مستقل برای پیج اقتصادی و ردیف مستقل برای پیج حرفه‌ای)
    dur_label = {30: "یک‌ماهه (۳۰ روز)", 90: "سه‌ماهه (۹۰ روز)", 365: "یک‌ساله (۳۶۵ روز)"}.get(
        duration_days, f"{duration_days} روز"
    )
    line_items = []
    if kind == "purchase":
        if economy_pages > 0:
            line_items.append(
                {
                    "tier": "economy",
                    "title": f"اشتراک {economy_pages} پیج اقتصادی وین دایرکت",
                    "subtitle": f"تا ۳۰٬۰۰۰ فالوور · مدت: {dur_label}",
                    "pages": economy_pages,
                    "base": bundle["economy_gross"],
                    "discount": bundle["economy_discount"],
                    "after_discount": bundle["economy_net"],
                    "total": bundle["economy_net"],
                }
            )
        if pro_pages > 0:
            line_items.append(
                {
                    "tier": "pro",
                    "title": f"اشتراک {pro_pages} پیج حرفه‌ای وین دایرکت",
                    "subtitle": f"بالای ۳۰٬۰۰۰ فالوور · مدت: {dur_label}",
                    "pages": pro_pages,
                    "base": bundle["pro_gross"],
                    "discount": bundle["pro_discount"],
                    "after_discount": bundle["pro_net"],
                    "total": bundle["pro_net"],
                }
            )
    else:
        # برای upgrade و upgrade_renew: سهم هر دسته (اقتصادی / حرفه‌ای) را با نسبت واقعی قیمت پایه و تخفیف تفکیک می‌کنیم
        order_sub_net = upgrade_cost + renew_cost
        total_bundle_net = max(1, bundle["final_price"])
        eco_net_share = 0
        pro_net_share = 0
        eco_gross_share = 0
        pro_gross_share = 0
        if economy_pages > 0 and pro_pages > 0:
            eco_net_share = money(Decimal(order_sub_net) * Decimal(bundle["economy_net"]) / Decimal(total_bundle_net))
            pro_net_share = max(0, order_sub_net - eco_net_share)
            eco_ratio = Decimal(bundle["economy_gross"]) / Decimal(max(1, bundle["economy_net"]))
            pro_ratio = Decimal(bundle["pro_gross"]) / Decimal(max(1, bundle["pro_net"]))
            eco_gross_share = max(eco_net_share, money(Decimal(eco_net_share) * eco_ratio))
            pro_gross_share = max(pro_net_share, money(Decimal(pro_net_share) * pro_ratio))
        elif economy_pages > 0:
            eco_net_share = order_sub_net
            eco_ratio = Decimal(bundle["economy_gross"]) / Decimal(max(1, bundle["economy_net"]))
            eco_gross_share = max(eco_net_share, money(Decimal(eco_net_share) * eco_ratio))
        elif pro_pages > 0:
            pro_net_share = order_sub_net
            pro_ratio = Decimal(bundle["pro_gross"]) / Decimal(max(1, bundle["pro_net"]))
            pro_gross_share = max(pro_net_share, money(Decimal(pro_net_share) * pro_ratio))

        kind_lbl = "ارتقا و تمدید" if kind == "upgrade_renew" else "ارتقا / افزودن پیج"
        if economy_pages > 0:
            line_items.append(
                {
                    "tier": "economy",
                    "title": f"اشتراک {economy_pages} پیج اقتصادی وین دایرکت",
                    "subtitle": f"{kind_lbl} · تا ۳۰٬۰۰۰ فالوور · مدت: {dur_label}",
                    "pages": economy_pages,
                    "base": eco_gross_share,
                    "discount": max(0, eco_gross_share - eco_net_share),
                    "after_discount": eco_net_share,
                    "total": eco_net_share,
                }
            )
        if pro_pages > 0:
            line_items.append(
                {
                    "tier": "pro",
                    "title": f"اشتراک {pro_pages} پیج حرفه‌ای وین دایرکت",
                    "subtitle": f"{kind_lbl} · بالای ۳۰٬۰۰۰ فالوور · مدت: {dur_label}",
                    "pages": pro_pages,
                    "base": pro_gross_share,
                    "discount": max(0, pro_gross_share - pro_net_share),
                    "after_discount": pro_net_share,
                    "total": pro_net_share,
                }
            )

    if mismatch_penalty > 0:
        line_items.append(
            {
                "tier": "penalty",
                "title": "هزینه تغییر زیرساخت سطح فالوور پیج",
                "subtitle": "تطبیق ظرفیت پیج بالای ۳۰٬۰۰۰ فالوور",
                "pages": 0,
                "base": mismatch_penalty,
                "discount": 0,
                "after_discount": mismatch_penalty,
                "total": mismatch_penalty,
            }
        )

    gross_base = sum(int(it["base"]) for it in line_items)
    net = sum(int(it["after_discount"]) for it in line_items)
    real_discount = max(0, gross_base - net)
    vat = money(Decimal(net) * Decimal(str(constants.VAT_PERCENT)))
    buyer_gift_days = constants.WINDIRECT_BUYER_GIFT_DAYS if referral else 0
    owner_gift_days = (
        constants.WINDIRECT_REFERRER_GIFT_DAYS
        if (referral and referral.role == ReferralCode.Role.CUSTOMER)
        else 0
    )

    return {
        "pricing_v2": True,
        "plan_name": _bundle_plan_name(economy_pages, pro_pages),
        "capabilities": _bundle_capabilities(economy_pages, pro_pages),
        "economy_pages": economy_pages,
        "pro_pages": pro_pages,
        "total_pages": economy_pages + pro_pages,
        "duration_days": duration_days,
        "months": bundle["months"],
        "economy_monthly": bundle["economy_monthly"],
        "pro_monthly": bundle["pro_monthly"],
        "monthly_total": bundle["monthly_total"],
        "gross_total": bundle["gross_total"],
        "subtotal": bundle["subtotal"],
        "tier_discount_amount": bundle["tier_discount_amount"],
        "period_discount_percent": bundle["period_discount_percent"],
        "period_discount_amount": bundle["period_discount_amount"],
        "total_discount": bundle["total_discount"],
        "upgrade_cost": upgrade_cost,
        "renew_cost": renew_cost,
        "mismatch_penalty": mismatch_penalty,
        "line_items": line_items,
        "base": gross_base,
        "discount": real_discount,
        "net": net,
        "vat": vat,
        "total": net + vat,
        "vat_rate": str(constants.VAT_PERCENT),
        "quoted_at": now.isoformat(),
        "upgrades": upgrades,
        "referral_code": referral.code if referral else "",
        "referral_role": referral.role if referral else "",
        "buyer_gift_days": buyer_gift_days,
        "owner_gift_days": owner_gift_days,
        "api_daily_unit_price": daily_api_unit,
        "api_cost_estimate": api_cost_estimate,
        "server_maintenance_percent": constants.WINDIRECT_SERVER_MAINTENANCE_PERCENT,
        "maintenance_percent": constants.WINDIRECT_SERVER_MAINTENANCE_PERCENT,
        "ceo_pool_percent": constants.WINDIRECT_CEO_POOL_PERCENT,
        "developer_pool_percent": constants.WINDIRECT_DEVELOPER_POOL_PERCENT,
    }


def _sync_pending_order_and_invoice(order, account, offer, kind, quote, referral):
    """سفارش و فاکتور پرداخت‌نشده قبلی را به‌روزرسانی می‌کند (مدل تک‌سفارش باز)."""
    order.offer = offer
    order.kind = kind
    order.quote = quote
    order.referral = referral
    order.account_revision = account.revision
    order.save(
        update_fields=["offer", "kind", "quote", "referral", "account_revision", "updated_at"]
    )
    invoice = getattr(order, "invoice", None)
    if invoice is not None and not invoice.is_paid:
        from payment.models import Payment

        invoice.base_plan_cost = quote["base"]
        invoice.plan_discount_amount = quote["discount"]
        invoice.plan_cost = quote["net"]
        invoice.plan_vat = quote["vat"]
        invoice.discount_amount = quote["discount"]
        invoice.total_amount = quote["base"]
        invoice.payable_amount = quote["total"]
        invoice.total_vat = quote["vat"]
        invoice.base_commission = quote["base"]
        invoice.commission = quote["net"]
        invoice.description = (
            f"{order.get_kind_display()} {quote['plan_name']} ({quote['duration_days']} روزه) وین دایرکت"
        )
        invoice.save(
            update_fields=[
                "base_plan_cost",
                "plan_discount_amount",
                "plan_cost",
                "plan_vat",
                "discount_amount",
                "total_amount",
                "payable_amount",
                "total_vat",
                "base_commission",
                "commission",
                "description",
            ]
        )
        invoice.payments.filter(status=Payment.Status.PENDING).update(
            status=Payment.Status.FAILED
        )
    return order


@transaction.atomic
def create_bundle_order(
    user,
    *,
    economy_pages: int,
    pro_pages: int,
    duration_days: int = 30,
    kind: str = "purchase",
    referral_code: str = "",
) -> SubscriptionOrder:
    """سفارش سبد پویا (اقتصادی + حرفه‌ای) را می‌سازد یا سفارش pending قبلی را ویرایش می‌کند."""
    account_for(user)
    account = SubscriptionAccount.objects.select_for_update().get(user=user)
    referral = validate_referral_code(user, referral_code) if referral_code else None
    offer = get_canonical_bundle_offer(duration_days)
    quote = _build_bundle_quote(
        account,
        economy_pages=economy_pages,
        pro_pages=pro_pages,
        duration_days=duration_days,
        kind=kind,
        referral=referral,
    )

    order = (
        SubscriptionOrder.objects.select_for_update()
        .filter(user=user, status="pending")
        .order_by("-pk")
        .first()
    )
    if order:
        return _sync_pending_order_and_invoice(order, account, offer, kind, quote, referral)

    return SubscriptionOrder.objects.create(
        user=user,
        offer=offer,
        kind=kind,
        quote=quote,
        referral=referral,
        account_revision=account.revision,
    )


@transaction.atomic
def create_order(user, offer, kind="purchase", referral_code="", coupon_code=""):
    """سازگاری با آفرهای کانونیکال و تست‌های قبلی — به صورت خودکار به سبد پویا مپ می‌شود."""
    offer = SubscriptionOffer.objects.select_related("plan").get(pk=offer.pk)
    plan = offer.plan
    if plan.level >= 2:
        eco, pro = 0, max(1, int(plan.max_pages or 1))
    else:
        eco, pro = max(1, int(plan.max_pages or 1)), 0
    return create_bundle_order(
        user,
        economy_pages=eco,
        pro_pages=pro,
        duration_days=offer.duration_days,
        kind=kind,
        referral_code=referral_code,
    )


@transaction.atomic
def update_order_referral(order: SubscriptionOrder, user, raw_code: str) -> SubscriptionOrder:
    """کد معرف را روی یک سفارش در انتظار پرداخت اعمال یا حذف می‌کند."""
    order = SubscriptionOrder.objects.select_for_update().get(
        pk=order.pk, user=user, status=SubscriptionOrder.Status.PENDING
    )
    account = SubscriptionAccount.objects.select_for_update().get(user=user)
    referral = validate_referral_code(user, raw_code) if raw_code else None

    q = order.quote or {}
    eco = int(q.get("economy_pages", 1))
    pro = int(q.get("pro_pages", 0))
    days = int(q.get("duration_days", order.offer.duration_days))

    new_quote = _build_bundle_quote(
        account,
        economy_pages=eco,
        pro_pages=pro,
        duration_days=days,
        kind=order.kind,
        referral=referral,
    )
    return _sync_pending_order_and_invoice(order, account, order.offer, order.kind, new_quote, referral)


def validate_order(order, account, now=None):
    """سفارش قدیمی یا ناسازگار با تغییرات حساب را پیش از برداشت رد می‌کند."""
    now = now or timezone.now()
    if order.status != "pending" or account.revision != order.account_revision:
        raise ValidationError(
            "سفارش منقضی شده یا وضعیت اشتراک تغییر کرده است؛ سفارش جدید بسازید."
        )
    if (
        order.kind in ("upgrade", "upgrade_renew")
        and not account.periods.filter(
            pk__in=[row["period_id"] for row in order.quote.get("upgrades", [])],
            is_superseded=False,
            ends_at__gt=now,
        ).exists()
    ):
        raise ValidationError(
            "دورهٔ قابل ارتقا پایان یافته است؛ سفارش خرید جدید بسازید."
        )
    if order.referral_id:
        if order.referral.owner_id == order.user_id:
            raise ValidationError("استفاده از کد معرف خودتان مجاز نیست.")
        if ReferralRedemption.objects.filter(
            buyer=order.user, referral_id=order.referral_id
        ).exists():
            raise ValidationError("شما قبلاً از این کد معرف استفاده کرده‌اید.")


def _grant_gift(account, redemption, days, buyer_period=None):
    """هدیه را به دورهٔ پولی فعال اضافه یا برای خرید بعدی ذخیره می‌کند."""
    if not days or days <= 0:
        return
    gift = SubscriptionGift.objects.create(
        account=account, redemption=redemption, days=days
    )
    periods = remaining_periods(account)
    paid_periods = [period for period in periods if period.kind != "trial"]
    eligible = buyer_period or (paid_periods[-1] if paid_periods else None)
    if eligible:
        gift.period = _append_period(
            account,
            eligible.offer,
            eligible.capabilities,
            eligible.plan_name,
            days,
            "gift",
            order=redemption.order if buyer_period else None,
            reference_days=eligible.duration_days,
        )
        gift.save(update_fields=["period"])
    else:
        account.banked_gift_days += days


def _apply_upgrade_periods(order, account, quote):
    """دوره‌های باقی‌ماندهٔ قبلی را به ظرفیت جدید ارتقا می‌دهد."""
    quoted_at = datetime.fromisoformat(quote["quoted_at"])
    last_created = None
    for row in quote.get("upgrades", []):
        period = UserSubscription.objects.select_for_update().get(
            pk=row["period_id"], account=account
        )
        start = as_datetime(period.starts_at)
        end = as_datetime(period.ends_at)
        if start < quoted_at:
            period.ends_at = quoted_at
            period.save(update_fields=["ends_at"])
            start = quoted_at
        else:
            period.is_superseded = True
            period.save(update_fields=["is_superseded"])
        last_created = UserSubscription.objects.create(
            account=account,
            offer_id=row["offer_id"],
            order=order,
            kind="paid",
            starts_at=start,
            ends_at=end,
            capabilities=quote["capabilities"],
            plan_name=quote["plan_name"],
            duration_days=period.duration_days,
            credit_daily=Decimal(row["daily"]),
        )
    return last_created


def fulfil_order(order, account):
    """پس از تأیید پرداخت، دسترسی، هدیه‌های ۳ روزه، کد معرف مشتری و انتساب بازاریابی را اعمال می‌کند."""
    now = timezone.now()
    quote = order.quote
    buyer_period = None

    if order.kind == "purchase":
        renew_cost = Decimal(quote.get("renew_cost", quote["net"]))
        buyer_period = _append_period(
            account,
            order.offer,
            quote["capabilities"],
            quote["plan_name"],
            quote["duration_days"],
            "paid",
            order=order,
            credit_daily=renew_cost / Decimal(quote["duration_days"]),
            now=now,
            reference_days=quote["duration_days"],
        )
    elif order.kind == "upgrade":
        buyer_period = _apply_upgrade_periods(order, account, quote)
    elif order.kind == "upgrade_renew":
        _apply_upgrade_periods(order, account, quote)
        renew_cost = Decimal(quote.get("renew_cost", order.offer.price))
        buyer_period = _append_period(
            account,
            order.offer,
            quote["capabilities"],
            quote["plan_name"],
            quote["duration_days"],
            "paid",
            order=order,
            credit_daily=renew_cost / Decimal(quote["duration_days"]),
            now=now,
            reference_days=quote["duration_days"],
        )

    # مصرف روزهای هدیهٔ ذخیره‌شده قبلی
    if account.banked_gift_days and buyer_period is not None:
        gift_period = _append_period(
            account,
            buyer_period.offer,
            quote["capabilities"],
            quote["plan_name"],
            account.banked_gift_days,
            "gift",
            order=order,
            reference_days=quote["duration_days"],
        )
        account.gifts.filter(period__isnull=True).update(period=gift_period)
        account.banked_gift_days = 0

    # اعمال هدیه‌های ۳ روزهٔ کد معرف و ثبت انتساب بازاریابی (فقط ۱ نسل برای جذب مستقیم)
    if order.referral_id:
        referral = ReferralCode.objects.select_related("owner", "parent_partner").get(
            pk=order.referral_id
        )
        buyer_days = int(quote.get("buyer_gift_days", constants.WINDIRECT_BUYER_GIFT_DAYS))
        owner_days = (
            int(quote.get("owner_gift_days", constants.WINDIRECT_REFERRER_GIFT_DAYS))
            if referral.role == ReferralCode.Role.CUSTOMER
            else 0
        )
        redemption = ReferralRedemption.objects.create(
            buyer=order.user,
            referral=referral,
            order=order,
            buyer_days=buyer_days,
            owner_days=owner_days,
        )
        _grant_gift(account, redemption, buyer_days, buyer_period=buyer_period)
        if owner_days > 0:
            owner_account = SubscriptionAccount.objects.select_for_update().get(
                user=referral.owner
            )
            _grant_gift(owner_account, redemption, owner_days)
            owner_account.revision += 1
            owner_account.save(update_fields=["banked_gift_days", "revision"])

        # انتساب مادام‌العمر شریک تجاری فقط در جذب مستقیم توسط شریک تجاری یا بازاریاب زیرمجموعه
        # (در جذب توسط مشتری عادی، انتساب ثبت نمی‌شود تا زنجیره به نسل ۱ محدود بماند!)
        if not account.acquired_by_partner_id:
            if referral.role == ReferralCode.Role.PARTNER:
                account.acquired_by_partner = referral.owner
                account.acquired_via_referral = referral
            elif referral.role == ReferralCode.Role.MARKETER and referral.parent_partner_id:
                account.acquired_by_partner = referral.parent_partner
                account.acquired_by_marketer = referral.owner
                account.acquired_via_referral = referral

    # پاک‌سازی جریمه معلق عدم تطابق فالوور اگر در این سفارش پرداخت شده است
    if int(quote.get("mismatch_penalty") or 0) > 0:
        account.pending_mismatch_penalty = 0

    account.first_paid_at = account.first_paid_at or now
    account.highest_level = max(account.highest_level, int(quote["capabilities"].get("level", 1)))
    account.revision += 1
    account.save(
        update_fields=[
            "first_paid_at",
            "highest_level",
            "revision",
            "banked_gift_days",
            "acquired_by_partner",
            "acquired_by_marketer",
            "acquired_via_referral",
            "pending_mismatch_penalty",
        ]
    )

    # ساخت خودکار کد معرف اختصاصی برای مشتری پس از خرید موفق
    ensure_customer_referral_code(order.user)

    order.status = "paid"
    order.settled_at = now
    order.save(update_fields=["status", "settled_at"])