"""مدیریت پلن‌ها، اشتراک‌ها، کوپن‌ها و سوابق مالی وین دایرکت در پنل ادمین."""

from datetime import timedelta

from django.contrib import admin
from django.db import transaction
from django.utils import timezone
from django_jalali.admin.filters import JDateFieldListFilter
from core.utils.admin_utils import format_datetime
from windirect.subscriptions.models import (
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
from windirect.subscriptions.services import as_datetime


class OfferInline(admin.TabularInline):
    """قیمت دوره‌ها را در صفحهٔ پلن قابل مدیریت می‌کند."""

    model = SubscriptionOffer
    extra = 0
    fields = ("duration_days", "price", "is_active")


@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(admin.ModelAdmin):
    """مدیریت امکانات، سقف پیج و عرضهٔ پلن."""

    list_display = (
        "id",
        "name",
        "code",
        "level",
        "is_trial",
        "max_pages",
        "is_active",
        "is_featured",
    )
    list_filter = ("is_active", "is_trial", "forms", "showcases")
    search_fields = ("name", "code")
    prepopulated_fields = {"code": ("name",)}
    readonly_fields = ("created_at", "updated_at")
    inlines = (OfferInline,)
    fieldsets = (
        (
            "اطلاعات پلن",
            {"fields": ("name", "code", "description", "level", "is_trial")},
        ),
        (
            "امکانات",
            {
                "fields": (
                    "smart_comments",
                    "smart_direct",
                    "showcases",
                    "forms",
                    "max_pages",
                )
            },
        ),
        ("عرضه", {"fields": ("is_active", "is_featured", "position")}),
        ("تاریخچه", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )


@admin.register(SubscriptionOffer)
class SubscriptionOfferAdmin(admin.ModelAdmin):
    """مدیریت قیمت دوره‌های پلن؛ قیمت صفر فقط برای دورهٔ رایگان فعال است."""

    list_display = ("id", "plan", "duration_days", "price", "is_active")
    list_filter = ("is_active", "duration_days", "plan")
    search_fields = ("plan__name", "plan__code")
    autocomplete_fields = ("plan",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(ReferralCode)
class ReferralCodeAdmin(admin.ModelAdmin):
    """تخصیص کد معرف به یک کاربر و کنترل فعال بودن آن."""

    list_display = ("id", "code", "owner", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("code", "owner__phone_number", "owner__nickname")
    autocomplete_fields = ("owner",)
    readonly_fields = ("created_at",)


class SubscriptionRecordAdmin(admin.ModelAdmin):
    """پایهٔ مشترک ادمین سوابق اشتراک با تاریخ شمسی و دسترسی کامل طبق مجوزهای استاندارد جنگو."""

    list_per_page = 25

    @admin.display(description="تاریخ ثبت", ordering="created_at")
    def registered_at(self, obj):
        """تاریخ را با قالب ادمین پروژه نمایش می‌دهد."""
        return format_datetime(obj.created_at) if obj.pk else "—"


@admin.register(SubscriptionAccount)
class SubscriptionAccountAdmin(SubscriptionRecordAdmin):
    """مدیریت حساب اشتراک کاربران، ریست دوره رایگان و سوابق."""

    list_display = (
        "id",
        "user",
        "trial_used_at",
        "first_paid_at",
        "highest_level",
        "banked_gift_days",
    )
    search_fields = ("user__phone_number", "user__nickname")
    autocomplete_fields = ("user",)
    list_select_related = ("user",)
    readonly_fields = ("created_at",)
    actions = ("action_reset_trial",)

    @admin.action(description="🔄 ریست دوره رایگان (حذف دوره‌های تست بدون سفارش و آزادسازی trial)")
    @transaction.atomic
    def action_reset_trial(self, request, queryset):
        """دوره رایگان کاربران انتخاب‌شده را ریست می‌کند تا امکان فعال‌سازی مجدد در تست فراهم شود."""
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
    """مدیریت سفارش‌های اشتراک و قیمت قطعی آن‌ها."""

    list_display = ("id", "user", "offer", "kind", "status", "registered_at")
    list_filter = ("kind", "status", ("created_at", JDateFieldListFilter))
    search_fields = ("user__phone_number", "offer__plan__name")
    autocomplete_fields = ("user", "offer", "referral")
    list_select_related = ("user", "offer__plan")
    readonly_fields = ("created_at",)


@admin.register(UserSubscription)
class UserSubscriptionAdmin(SubscriptionRecordAdmin):
    """مدیریت بازه‌های اشتراک و نسخهٔ امکانات هر خرید."""

    list_display = (
        "id",
        "account",
        "plan_name",
        "kind",
        "starts_at",
        "ends_at",
        "is_superseded",
    )
    list_filter = ("kind", "is_superseded", ("ends_at", JDateFieldListFilter))
    search_fields = ("account__user__phone_number", "plan_name")
    autocomplete_fields = ("account", "offer", "order")
    list_select_related = ("account__user",)
    readonly_fields = ("created_at",)
    actions = ("action_extend_30_days",)

    @admin.action(description="⏱️ تمدید ۳۰ روزه دوره‌های انتخاب‌شده")
    @transaction.atomic
    def action_extend_30_days(self, request, queryset):
        """پایان دوره‌های انتخاب‌شده را ۳۰ روز جلو می‌برد (یا از اکنون ۳۰ روز تمدید می‌کند)."""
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
    """مدیریت معرفی‌های موفق و پاداش ثبت‌شده."""

    list_display = (
        "id",
        "buyer",
        "referral",
        "order",
        "buyer_days",
        "owner_days",
        "registered_at",
    )
    search_fields = ("buyer__phone_number", "referral__code")
    autocomplete_fields = ("buyer", "referral", "order")
    list_select_related = ("buyer", "referral", "order")
    readonly_fields = ("created_at",)


@admin.register(SubscriptionGift)
class SubscriptionGiftAdmin(SubscriptionRecordAdmin):
    """مدیریت تخصیص روزهای هدیه به دوره یا ذخیره برای خرید بعدی."""

    list_display = ("id", "account", "days", "period", "registered_at")
    search_fields = ("account__user__phone_number", "redemption__referral__code")
    autocomplete_fields = ("account", "redemption", "period")
    list_select_related = ("account__user", "period")
    readonly_fields = ("created_at",)


@admin.register(WindirectCoupon)
class WindirectCouponAdmin(admin.ModelAdmin):
    """مدیریت کدهای تخفیف اختصاصی وین دایرکت."""

    list_display = (
        "id",
        "code",
        "discount_type",
        "value",
        "used_count",
        "max_uses",
        "expires_at",
        "is_active",
    )
    list_filter = ("is_active", "discount_type", ("expires_at", JDateFieldListFilter))
    search_fields = ("code",)
    list_editable = ("is_active",)
    readonly_fields = ("created_at", "updated_at")
