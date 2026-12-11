"""پنل ادمین سیستم توکنی، کدهای معرف ۵ رقمی و تسهیم درآمد وین فوروارد."""

from django.contrib import admin
from django.db import transaction

from .models import (
    ForwardAffiliateCommission,
    ForwardCoupon,
    ForwardReferralCode,
    ForwardReferralRedemption,
    ForwardSubscriptionAccount,
    ForwardSubscriptionOrder,
    ForwardSubscriptionPlan,
    ForwardTokenTransaction,
)
from .services import credit_tokens_atomic


@admin.register(ForwardSubscriptionPlan)
class ForwardSubscriptionPlanAdmin(admin.ModelAdmin):
    """مدیریت بسته‌های فروش توکن در پنل ادمین."""

    list_display = ("id", "name", "code", "tokens_amount", "price_per_platform", "discount_percent", "is_trial", "is_featured", "is_active", "position")
    list_editable = ("tokens_amount", "price_per_platform", "discount_percent", "is_featured", "is_active", "position")
    list_filter = ("is_trial", "is_active", "is_featured")
    search_fields = ("name", "code")
    ordering = ("position", "tokens_amount")


@admin.register(ForwardReferralCode)
class ForwardReferralCodeAdmin(admin.ModelAdmin):
    """مدیریت کدهای معرف ۵ رقمی وین فوروارد (تولید خودکار؛ ویرایش کد فقط توسط سوپریوزر)."""

    list_display = ("id", "code", "owner", "role", "parent_partner", "is_active", "created_at")
    list_filter = ("role", "is_active")
    search_fields = ("code", "owner__phone_number", "owner__nickname", "parent_partner__phone_number")
    autocomplete_fields = ("owner", "parent_partner")
    readonly_fields = ("created_at",)

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj is not None and not request.user.is_superuser:
            ro.append("code")
        return tuple(ro)


@admin.register(ForwardSubscriptionAccount)
class ForwardSubscriptionAccountAdmin(admin.ModelAdmin):
    """مدیریت کیف توکن کاربران — امکان افزایش یا کاهش مستقیم توکن هر کاربر با ثبت خودکار سند."""

    list_display = (
        "id",
        "user",
        "token_balance",
        "total_tokens_earned",
        "total_tokens_spent",
        "acquired_by_partner",
        "acquired_by_marketer",
        "first_paid_at",
    )
    search_fields = ("user__phone_number", "user__nickname", "user__username")
    autocomplete_fields = ("user", "acquired_by_partner", "acquired_by_marketer", "acquired_via_referral")
    readonly_fields = ("created_at",)
    actions = ("action_add_500_tokens", "action_add_2000_tokens", "action_reset_balance")

    def save_model(self, request, obj, form, change):
        """ثبت خودکار تراکنش admin_adjust در صورت تغییر دستی موجودی توکن کاربر توسط مدیر."""
        old_balance = 0
        if change and obj.pk:
            prev = ForwardSubscriptionAccount.objects.filter(pk=obj.pk).only("token_balance").first()
            if prev:
                old_balance = int(prev.token_balance)
        new_balance = int(obj.token_balance or 0)
        delta = new_balance - old_balance
        if delta > 0:
            obj.total_tokens_earned = int(obj.total_tokens_earned or 0) + delta
        super().save_model(request, obj, form, change)
        if delta != 0:
            ForwardTokenTransaction.objects.create(
                user=obj.user,
                tx_type=ForwardTokenTransaction.TxType.ADMIN_ADJUST,
                amount=delta,
                balance_after=obj.token_balance,
                description=f"ویرایش دستی توسط ادمین ({request.user})",
            )

    @admin.action(description="🎁 افزودن ۵۰۰ توکن هدیه به کاربران انتخاب‌شده")
    def action_add_500_tokens(self, request, queryset):
        for acc in queryset.select_related("user"):
            credit_tokens_atomic(
                acc.user,
                500,
                ForwardTokenTransaction.TxType.ADMIN_ADJUST,
                description=f"هدیه ۵۰۰ توکنی توسط ادمین ({request.user})",
            )
        self.message_user(request, f"۵۰۰ توکن به {queryset.count()} کاربر اضافه شد.")

    @admin.action(description="🎁 افزودن ۲,۰۰۰ توکن هدیه به کاربران انتخاب‌شده")
    def action_add_2000_tokens(self, request, queryset):
        for acc in queryset.select_related("user"):
            credit_tokens_atomic(
                acc.user,
                2000,
                ForwardTokenTransaction.TxType.ADMIN_ADJUST,
                description=f"هدیه ۲,۰۰۰ توکنی توسط ادمین ({request.user})",
            )
        self.message_user(request, f"۲,۰۰۰ توکن به {queryset.count()} کاربر اضافه شد.")

    @admin.action(description="🔄 صفر کردن موجودی توکن کاربران انتخاب‌شده")
    @transaction.atomic
    def action_reset_balance(self, request, queryset):
        for acc in queryset.select_related("user").select_for_update():
            old_b = int(acc.token_balance)
            if old_b > 0:
                acc.token_balance = 0
                acc.save(update_fields=["token_balance"])
                ForwardTokenTransaction.objects.create(
                    user=acc.user,
                    tx_type=ForwardTokenTransaction.TxType.ADMIN_ADJUST,
                    amount=-old_b,
                    balance_after=0,
                    description=f"صفر کردن موجودی توسط ادمین ({request.user})",
                )
        self.message_user(request, "موجودی کاربران انتخاب‌شده صفر شد.")


@admin.register(ForwardTokenTransaction)
class ForwardTokenTransactionAdmin(admin.ModelAdmin):
    """دفترکل کامل تراکنش‌های توکن کاربران."""

    list_display = ("id", "user", "tx_type", "amount", "balance_after", "broadcast_job_id", "description", "created_at")
    list_filter = ("tx_type", "created_at")
    search_fields = ("user__phone_number", "user__nickname", "description")
    readonly_fields = ("user", "tx_type", "amount", "balance_after", "description", "broadcast_job_id", "created_at")


@admin.register(ForwardSubscriptionOrder)
class ForwardSubscriptionOrderAdmin(admin.ModelAdmin):
    """مدیریت سفارش‌های خرید بسته‌های توکن."""

    list_display = (
        "id",
        "user",
        "plan",
        "tokens_amount",
        "buyer_gift_tokens",
        "referral",
        "total_amount",
        "status",
        "paid_at",
        "created_at",
    )
    list_filter = ("status", "plan")
    search_fields = ("user__phone_number", "user__nickname", "referral__code")
    readonly_fields = ("created_at", "paid_at")


@admin.register(ForwardReferralRedemption)
class ForwardReferralRedemptionAdmin(admin.ModelAdmin):
    """دفتر استفاده‌های موفق از کد معرف وین فوروارد (فقط خواندنی)."""

    list_display = ("id", "buyer", "referral", "order", "buyer_tokens", "owner_tokens", "created_at")
    search_fields = ("buyer__phone_number", "referral__code", "referral__owner__phone_number")
    readonly_fields = ("buyer", "referral", "order", "buyer_tokens", "owner_tokens", "created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ForwardAffiliateCommission)
class ForwardAffiliateCommissionAdmin(admin.ModelAdmin):
    """دفترکل تسهیم درآمد ۵ حالته وین فوروارد (فقط خواندنی برای شفافیت مالی)."""

    list_display = (
        "id",
        "order",
        "scenario",
        "net_amount",
        "server_maintenance",
        "net_profit",
        "ceo_amount",
        "developer_amount",
        "partner_user",
        "partner_amount",
        "marketer_user",
        "marketer_amount",
        "paid_out",
        "created_at",
    )
    list_filter = ("scenario", "paid_out", "created_at")
    search_fields = (
        "order__user__phone_number",
        "partner_user__phone_number",
        "marketer_user__phone_number",
    )
    readonly_fields = (
        "order",
        "invoice_id",
        "scenario",
        "net_amount",
        "server_maintenance",
        "net_profit",
        "ceo_amount",
        "developer_amount",
        "partner_user",
        "partner_amount",
        "marketer_user",
        "marketer_amount",
        "paid_out",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ForwardCoupon)
class ForwardCouponAdmin(admin.ModelAdmin):
    """زیرساخت کد تخفیف وین فوروارد (آماده برای فعال‌سازی آینده)."""

    list_display = ("id", "code", "discount_type", "value", "used_count", "max_uses", "is_active", "expires_at")
    list_filter = ("discount_type", "is_active")
    search_fields = ("code",)
