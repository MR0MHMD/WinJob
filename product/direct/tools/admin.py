"""پنل ادمین یکپارچه ابزارهای تعاملی وین دایرکت (ویترین‌ساز و فرم‌ساز)."""

from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from django_jalali.admin.filters import JDateFieldListFilter

from core.utils.admin_utils import format_datetime
from product.direct.common.admin import ImmutableRecordAdmin, ToolAdmin, admin_pill
from .models import (
    ConversationForm,
    FormQuestion,
    FormSubmission,
    Showcase,
    ShowcaseCard,
)


class ShowcaseCardInline(admin.TabularInline):
    """کارت‌های مرتب‌شدهٔ یک ویترین (حداکثر ۱۰ کارت)."""

    model = ShowcaseCard
    extra = 0
    max_num = 10
    fields = ("position", "title", "subtitle", "media_upload", "image_url")
    autocomplete_fields = ("media_upload",)
    ordering = ("position", "pk")


@admin.register(Showcase)
class ShowcaseAdmin(ToolAdmin):
    """مدیریت ویترین‌های اسلایدی و کارت‌های زیرمجموعه."""

    list_display = ("id", "name", "connection", "cards_count", "is_active", "created_display")
    inlines = [ShowcaseCardInline]

    @admin.display(description=_("تعداد کارت"))
    def cards_count(self, obj):
        return obj.cards.count() if obj.pk else 0


class FormQuestionInline(admin.TabularInline):
    """سؤال‌های مرتب‌شدهٔ فرم مکالمه‌ای."""

    model = FormQuestion
    extra = 0
    max_num = 20
    fields = ("position", "prompt", "kind", "options")
    ordering = ("position", "pk")


@admin.register(ConversationForm)
class ConversationFormAdmin(ToolAdmin):
    """مدیریت فرم‌های مکالمه‌ای، تنظیمات ثبت پاسخ‌ها و سؤال‌ها."""

    list_display = (
        "id",
        "name",
        "connection",
        "questions_count",
        "submissions_count",
        "duplicate_policy_badge",
        "save_incomplete",
        "is_active",
        "created_display",
    )
    list_filter = (
        "is_active",
        "save_incomplete",
        "duplicate_policy",
        ("created_at", JDateFieldListFilter),
    )
    inlines = [FormQuestionInline]
    fieldsets = (
        (_("اطلاعات پایه"), {"fields": ("connection", "name", "is_active")}),
        (_("پیام‌ها"), {"fields": ("cancel_keyword", "completion_text")}),
        (
            _("تنظیمات ثبت و مدیریت پاسخ‌ها"),
            {
                "fields": (
                    "save_incomplete",
                    "duplicate_policy",
                    "already_submitted_text",
                    "session_timeout_minutes",
                )
            },
        ),
        (_("تاریخچه"), {"fields": ("created_display", "updated_display"), "classes": ("collapse",)}),
    )

    @admin.display(description=_("سؤال‌ها"))
    def questions_count(self, obj):
        return obj.questions.count() if obj.pk else 0

    @admin.display(description=_("پاسخ‌نامه‌ها"))
    def submissions_count(self, obj):
        return obj.submissions.count() if obj.pk else 0

    @admin.display(description=_("سیاست تکرار"), ordering="duplicate_policy")
    def duplicate_policy_badge(self, obj):
        colors = {
            ConversationForm.DuplicatePolicy.NEW_RECORD: "#2563eb",
            ConversationForm.DuplicatePolicy.OVERWRITE: "#d97706",
            ConversationForm.DuplicatePolicy.BLOCK: "#dc2626",
        }
        return admin_pill(obj.get_duplicate_policy_display(), colors.get(obj.duplicate_policy, "#52525b"))


@admin.register(FormSubmission)
class FormSubmissionAdmin(ImmutableRecordAdmin):
    """مدیریت پاسخ‌نامه‌های ثبت‌شدهٔ فرم‌ها."""

    list_display = (
        "id",
        "form",
        "connection",
        "sender_display",
        "status_badge",
        "answers_count",
        "created_display",
        "completed_display",
    )
    list_filter = ("status", ("created_at", JDateFieldListFilter))
    search_fields = ("sender_id", "sender_username", "form__name", "connection__username")
    autocomplete_fields = ("form", "connection")
    list_select_related = ("form", "connection")
    ordering = ("-created_at",)
    readonly_fields = ("created_display", "completed_display")

    @admin.display(description=_("کاربر"))
    def sender_display(self, obj):
        return f"@{obj.sender_username}" if obj.sender_username else obj.sender_id

    @admin.display(description=_("وضعیت"), ordering="status")
    def status_badge(self, obj):
        colors = {
            FormSubmission.Status.COMPLETED: "#15803d",
            FormSubmission.Status.ACTIVE: "#d97706",
            FormSubmission.Status.CANCELLED: "#b91c1c",
        }
        return admin_pill(obj.get_status_display(), colors.get(obj.status, "#52525b"))

    @admin.display(description=_("تعداد پاسخ"))
    def answers_count(self, obj):
        return len(obj.answers or [])

    @admin.display(description=_("تاریخ تکمیل"), ordering="completed_at")
    def completed_display(self, obj):
        return format_datetime(obj.completed_at) if obj.pk and obj.completed_at else "—"
