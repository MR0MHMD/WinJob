"""کلاس‌های پایهٔ مشترک پنل ادمین وین دایرکت."""

from django.contrib import admin
from django_jalali.admin.filters import JDateFieldListFilter
from core.utils.admin_utils import format_datetime


class ReadOnlyLogAdmin(admin.ModelAdmin):
    """پایهٔ مشترک ادمین لاگ‌ها با تاریخ شمسی و دسترسی کامل طبق مجوزهای استاندارد جنگو."""

    list_per_page = 25


class ToolAdmin(admin.ModelAdmin):
    """نمای مشترک ابزارها با جست‌وجو، فیلتر و تاریخ شمسی."""

    list_display = ("id", "name", "connection", "is_active", "created_display")
    list_filter = ("is_active", ("created_at", JDateFieldListFilter))
    search_fields = ("name", "connection__username", "connection__owner__phone_number")
    autocomplete_fields = ("connection",)
    list_select_related = ("connection",)
    readonly_fields = ("created_display", "updated_display")
    list_per_page = 25

    @admin.display(description="تاریخ ایجاد", ordering="created_at")
    def created_display(self, obj):
        """تاریخ ایجاد را با قالب مشترک ادمین نمایش می‌دهد."""
        return format_datetime(obj.created_at) if obj.pk else "—"

    @admin.display(description="آخرین ویرایش", ordering="updated_at")
    def updated_display(self, obj):
        """تاریخ ویرایش را با قالب مشترک ادمین نمایش می‌دهد."""
        return format_datetime(obj.updated_at) if obj.pk else "—"


class ImmutableRecordAdmin(admin.ModelAdmin):
    """پایهٔ مشترک ادمین سوابق با تاریخ شمسی و دسترسی کامل طبق مجوزهای استاندارد جنگو."""

    list_per_page = 25

    @admin.display(description="تاریخ ثبت", ordering="created_at")
    def created_display(self, obj):
        """زمان ثبت را با قالب مشترک نمایش می‌دهد."""
        return format_datetime(obj.created_at) if obj.pk else "—"
