"""کلاس‌های پایهٔ یکپارچه و استاندارد پنل ادمین وین دایرکت."""

from django.contrib import admin
from django.utils.html import format_html
from django_jalali.admin.filters import JDateFieldListFilter

from core.utils.admin_utils import format_datetime


def admin_pill(label: str, color: str, bg: str | None = None):
    """بج رنگی یکدست برای وضعیت‌ها و نوع‌ها در پنل ادمین وین دایرکت."""
    bg_color = bg or f"{color}1a"
    return format_html(
        '<span style="display:inline-block;padding:2px 9px;border-radius:999px;'
        'font-size:12px;font-weight:700;color:{};background:{};white-space:nowrap;">{}</span>',
        color,
        bg_color,
        label,
    )


class WindirectBaseAdmin(admin.ModelAdmin):
    """پایهٔ مشترک تمام مدل‌های ادمین وین دایرکت (صفحه‌بندی، تاریخ شمسی و ظاهر یکدست)."""

    list_per_page = 25
    save_on_top = True

    @admin.display(description="تاریخ ایجاد", ordering="created_at")
    def created_display(self, obj):
        return format_datetime(obj.created_at) if obj.pk and getattr(obj, "created_at", None) else "—"

    @admin.display(description="آخرین ویرایش", ordering="updated_at")
    def updated_display(self, obj):
        return format_datetime(obj.updated_at) if obj.pk and getattr(obj, "updated_at", None) else "—"


class ReadOnlyLogAdmin(WindirectBaseAdmin):
    """پایهٔ مشترک ادمین لاگ‌ها و رویدادها با تاریخ شمسی و دسترسی استاندارد جنگو."""

    save_on_top = False


class ToolAdmin(WindirectBaseAdmin):
    """پایهٔ مشترک ابزارهای تعاملی (ویترین‌ساز و فرم‌ساز) با جست‌وجو، فیلتر و تاریخ شمسی."""

    list_display = ("id", "name", "connection", "is_active", "created_display")
    list_filter = ("is_active", ("created_at", JDateFieldListFilter))
    search_fields = ("name", "connection__username", "connection__owner__phone_number")
    autocomplete_fields = ("connection",)
    list_select_related = ("connection",)
    list_editable = ("is_active",)
    readonly_fields = ("created_display", "updated_display")


class ImmutableRecordAdmin(WindirectBaseAdmin):
    """پایهٔ مشترک ادمین سوابق ثبت‌شده با تاریخ شمسی."""

    save_on_top = False
