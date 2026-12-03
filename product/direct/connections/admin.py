"""پنل ادمین یکپارچه حساب‌های متصل اینستاگرام در وین دایرکت با نمایش فالوور و دسته پیج."""

from django.contrib import admin
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _
from django_jalali.admin.filters import JDateFieldListFilter

from product.direct.automations.inline_admin import AutomationInline
from product.direct.common.admin import WindirectBaseAdmin, admin_pill
from .models import InstagramConnection


@admin.register(InstagramConnection)
class InstagramConnectionAdmin(WindirectBaseAdmin):
    list_display = (
        "id",
        "avatar_preview",
        "username",
        "owner_phone",
        "followers_count",
        "tier_badge",
        "status_badge",
        "automations_count",
        "created_display",
    )
    list_filter = ("status", "follower_tier", ("created_at", JDateFieldListFilter))
    search_fields = (
        "username",
        "instagram_user_id",
        "owner__phone_number",
        "owner__nickname",
    )
    autocomplete_fields = ("owner",)
    list_select_related = ("owner",)
    ordering = ("-created_at",)
    readonly_fields = (
        "avatar_preview_large",
        "created_display",
        "updated_display",
        "followers_synced_at",
        "automations_count",
    )
    inlines = [AutomationInline]
    fieldsets = (
        (_("اطلاعات حساب"), {"fields": ("owner", "username", "instagram_user_id")}),
        (_("فالوور و دسته پیج"), {"fields": ("followers_count", "media_count", "follower_tier", "followers_synced_at")}),
        (_("تصویر پروفایل"), {"fields": ("profile_picture", "avatar_preview_large")}),
        (_("وضعیت"), {"fields": ("status", "automations_count")}),
        (_("تاریخچه"), {"fields": ("created_display", "updated_display"), "classes": ("collapse",)}),
    )

    @admin.display(description=_("دسته"), ordering="follower_tier")
    def tier_badge(self, obj):
        tier = obj.computed_follower_tier
        if tier == InstagramConnection.FollowerTier.PRO:
            return admin_pill("حرفه‌ای", "#db2777")
        return admin_pill("اقتصادی", "#7c3aed")

    @admin.display(description=_("تصویر"))
    def avatar_preview(self, obj):
        if obj.profile_picture:
            return format_html(
                '<img src="{}" style="width:38px;height:38px;border-radius:50%;object-fit:cover;'
                'box-shadow:0 2px 6px rgba(0,0,0,0.15);" />',
                obj.profile_picture.url,
            )
        initial = (obj.username or "?")[0].upper()
        return format_html(
            '<div style="width:38px;height:38px;border-radius:50%;'
            'background:linear-gradient(135deg,#e85d8c,#7c5cff);color:#fff;font-weight:700;'
            'font-size:15px;display:flex;align-items:center;justify-content:center;">{}</div>',
            initial,
        )

    @admin.display(description=_("پیش‌نمایش تصویر"))
    def avatar_preview_large(self, obj):
        if not obj.pk:
            return "—"
        if obj.profile_picture:
            return format_html(
                '<div style="display:flex;align-items:center;gap:1.25rem;">'
                '<img src="{}" style="width:96px;height:96px;border-radius:50%;object-fit:cover;'
                'border:3px solid #e5e7eb;" />'
                '<div style="color:#6b7280;font-size:13px;">'
                '<div style="font-weight:700;margin-bottom:4px;">@{}</div>'
                '<div>تصویر پروفایل متصل‌شده</div></div></div>',
                obj.profile_picture.url,
                obj.username,
            )
        return mark_safe('<div style="color:#9ca3af;font-style:italic;">تصویری ثبت نشده است.</div>')

    @admin.display(description=_("شماره مالک"), ordering="owner__phone_number")
    def owner_phone(self, obj):
        return obj.owner.phone_number

    @admin.display(description=_("وضعیت اتصال"), ordering="status")
    def status_badge(self, obj):
        colors = {"simulated": "#2563eb", "connected": "#15803d", "disconnected": "#b91c1c"}
        return admin_pill(obj.get_status_display(), colors.get(obj.status, "#52525b"))

    @admin.display(description=_("تعداد قوانین"))
    def automations_count(self, obj):
        return obj.automations.count() if obj.pk else 0