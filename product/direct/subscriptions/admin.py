"""مدیریت پلن‌ها، اشتراک‌ها، کدهای معرف ۳ سطحی و تسهیم بازاریابی وین دایرکت در پنل ادمین."""

from datetime import timedelta

from django.contrib import admin
from django.db import transaction
from django.utils import timezone
from django_jalali.admin.filters import JDateFieldListFilter
from core.utils.admin_utils import format_datetime
from product.direct.subscriptions.models import (
    AffiliateCommission,
    ReferralCode,
    ReferralRedemption,
    SubscriptionAccount,
    SubscriptionGift,
    SubscriptionOffer,
    SubscriptionOrder,
    SubscriptionPlan,
    UserSubscription,
    WindirectCoupon,
)
from product.direct.subscriptions.services import as_datetime


class OfferInline(admin.TabularInline):
    model = SubscriptionOffer
    extra = 0
    fields = ("duration_days", "price", "is_active")


@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "code", "level", "is_trial", "max_pages", "is_active", "is_featured")
    list_filter = ("is_active", "is_trial")
    search_fields = ("name", "code")
    prepopulated_fields = {"code": ("name",)}
    readonly_fields = ("created_at", "updated_at")
    inlines = (OfferInline,)


@admin.register(SubscriptionOffer)
class SubscriptionOfferAdmin(admin.ModelAdmin):
    list_display = ("id", "plan", "duration_days", "price", "is_active")
    list_filter = ("is_active", "duration_days", "plan")
    search_fields = ("plan__name", "plan__code")
    autocomplete_fields = ("plan",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(ReferralCode)
class ReferralCodeAdmin(admin.ModelAdmin):
    """مدیریت کدهای معرف ۳ سطحی (کد ۵ رقمی خودکار؛ ویرایش کد فقط برای سوپریوزر مجاز است)."""

    list_display = ("id", "code", "role", "owner", "parent_partner", "is_active", "created_at")
    list_filter = ("role", "is_active")
    search_fields = ("code", "owner__phone_number", "owner__nickname", "parent_partner__phone_number")
    autocomplete_fields = ("owner", "parent_partner")
    list_select_related = ("owner", "parent_partner")
    list_editable = ("is_active",)
    readonly_fields = ("created_at",)

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if not request.user.is_superuser and "code" not in ro:
            ro.append("code")
        return tuple(ro)


class SubscriptionRecordAdmin(admin.ModelAdmin):
    list_per_page = 25

    @admin.display(description="تاریخ ثبت", ordering="created_at")
    def registered_at(self, obj):
        return format_datetime(obj.created_at) if obj.pk else "—"


@admin.register(SubscriptionAccount)
class SubscriptionAccountAdmin(SubscriptionRecordAdmin):
    list_display = (
        "id",
        "user",
        "trial_used_at",
        "first_paid_at",
        "acquired_by_partner",
        "pending_mismatch_penalty",
        "banked_gift_days",
    )
    search_fields = ("user__phone_number", "user__nickname", "acquired_by_partner__phone_number")
    autocomplete_fields = ("user", "acquired_by_partner", "acquired_by_marketer", "acquired_via_referral")
    list_select_related = ("user", "acquired_by_partner")
    readonly_fields = ("created_at",)
    actions = ("action_reset_trial",)

    @admin.action(description="🔄 ریست دوره رایگان (حذف دوره‌های تست بدون سفارش و آزادسازی trial)")
    @transaction.atomic
    def action_reset_trial(self, request, queryset):
        reset_count = 0
        deleted_periods = 0
        for acc in queryset.select_for_update():
            trial_periods = UserSubscription.objects.filter(
                account=acc,
                kind=UserSubscription.Kind.TRIAL,
                order__isnull=True,
            )
            SubscriptionGift.objects.filter(period__in=trial_periods).update(period=None)
            count, _ = trial_periods.delete()
            deleted_periods += count
            acc.trial_used_at = None
            acc.save(update_fields=["trial_used_at"])
            reset_count += 1
        self.message_user(
            request,
            f"دورهٔ رایگان برای {reset_count} حساب ریست شد ({deleted_periods} دورهٔ آزمایشی حذف شد).",
        )


@admin.register(SubscriptionOrder)
class SubscriptionOrderAdmin(SubscriptionRecordAdmin):
    list_display = ("id", "user", "offer", "kind", "status", "referral", "registered_at")
    list_filter = ("kind", "status", ("created_at", JDateFieldListFilter))
    search_fields = ("user__phone_number", "offer__plan__name", "referral__code")
    autocomplete_fields = ("user", "offer", "referral")
    list_select_related = ("user", "offer__plan", "referral")
    readonly_fields = ("created_at",)


@admin.register(UserSubscription)
class UserSubscriptionAdmin(SubscriptionRecordAdmin):
    list_display = ("id", "account", "plan_name", "kind", "starts_at", "ends_at", "is_superseded")
    list_filter = ("kind", "is_superseded", ("ends_at", JDateFieldListFilter))
    search_fields = ("account__user__phone_number", "plan_name")
    autocomplete_fields = ("account", "offer", "order")
    list_select_related = ("account__user",)
    readonly_fields = ("created_at",)
    actions = ("action_extend_30_days",)

    @admin.action(description="⏱️ تمدید ۳۰ روزه دوره‌های انتخاب‌شده")
    @transaction.atomic
    def action_extend_30_days(self, request, queryset):
        now = timezone.now()
        updated = 0
        for sub in queryset.select_for_update():
            current_end = as_datetime(sub.ends_at) if sub.ends_at else None
            base_time = current_end if current_end and current_end > now else now
            sub.ends_at = base_time + timedelta(days=30)
            sub.is_superseded = False
            sub.save(update_fields=["ends_at", "is_superseded"])
            updated += 1
        self.message_user(request, f"{updated} دورهٔ اشتراک به مدت ۳۰ روز تمدید شد.")


@admin.register(ReferralRedemption)
class ReferralRedemptionAdmin(SubscriptionRecordAdmin):
    list_display = ("id", "buyer", "referral", "order", "buyer_days", "owner_days", "registered_at")
    search_fields = ("buyer__phone_number", "referral__code")
    autocomplete_fields = ("buyer", "referral", "order")
    list_select_related = ("buyer", "referral", "order")
    readonly_fields = ("created_at",)


@admin.register(SubscriptionGift)
class SubscriptionGiftAdmin(SubscriptionRecordAdmin):
    list_display = ("id", "account", "days", "period", "registered_at")
    search_fields = ("account__user__phone_number", "redemption__referral__code")
    autocomplete_fields = ("account", "redemption", "period")
    list_select_related = ("account__user", "period")
    readonly_fields = ("created_at",)


@admin.register(AffiliateCommission)
class AffiliateCommissionAdmin(SubscriptionRecordAdmin):
    """دفتر کامل تسهیم ۵ حالته و تمدید مادام‌العمر وین دایرکت."""

    list_display = (
        "id",
        "order",
        "scenario",
        "net_amount",
        "api_cost",
        "server_maintenance",
        "net_profit",
        "ceo_amount",
        "developer_amount",
        "partner_user",
        "partner_amount",
        "marketer_user",
        "marketer_amount",
        "paid_out",
        "registered_at",
    )
    list_filter = ("scenario", "paid_out", ("created_at", JDateFieldListFilter))
    search_fields = (
        "order__user__phone_number",
        "partner_user__phone_number",
        "marketer_user__phone_number",
    )
    autocomplete_fields = ("order", "partner_user", "marketer_user")
    list_select_related = ("order", "partner_user", "marketer_user")
    readonly_fields = ("created_at",)


@admin.register(WindirectCoupon)
class WindirectCouponAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "discount_type", "value", "used_count", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code",)
    readonly_fields = ("created_at", "updated_at")
