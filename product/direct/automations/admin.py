"""پنل ادمین یکپارچه پاسخ هوشمند، آیتم‌های پیام، رویدادها، اجراها و فایل‌های رسانه."""

from django.contrib import admin, messages
from django.shortcuts import redirect
from django.urls import path
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST
from django_jalali.admin.filters import JDateFieldListFilter

from product.direct.common import boxapi
from product.direct.common.admin import ReadOnlyLogAdmin, WindirectBaseAdmin, admin_pill
from product.direct.constants import ORPHAN_MEDIA_GRACE_MINUTES
from .inline_admin import (
    CommentReplyInline,
    EventExecutionInline,
    ExecutionInline,
    KeywordInline,
)
from .models import (
    Automation,
    AutomationExecution,
    AutomationKeyword,
    AutomationResponseItem,
    CommentReplyTemplate,
    IncomingComment,
    IncomingDirectMessage,
    MediaUpload,
)
from .services_media import cleanup_orphan_media_uploads, get_orphan_media_queryset


class ResponseItemInline(admin.TabularInline):
    """آیتم‌های مرتب‌شدهٔ پاسخ دایرکت (حداکثر ۵ پیام) در صفحهٔ قانون."""

    model = AutomationResponseItem
    extra = 0
    max_num = 5
    fields = ("position", "kind", "text", "media_upload", "showcase", "conversation_form")
    autocomplete_fields = ("media_upload", "showcase", "conversation_form")
    ordering = ("position", "pk")


@admin.register(Automation)
class AutomationAdmin(WindirectBaseAdmin):
    """مدیریت یکپارچه قوانین پاسخ هوشمند (پست، استوری و دایرکت)."""

    list_display = (
        "id",
        "name",
        "connection",
        "target_badge",
        "channel_badge",
        "match_type",
        "keywords_display",
        "is_active",
        "executions_count",
        "created_display",
    )
    list_filter = (
        "is_active",
        "target_type",
        "reply_channel",
        "match_type",
        ("created_at", JDateFieldListFilter),
    )
    search_fields = (
        "name",
        "keywords__value",
        "post_media_id",
        "connection__username",
        "connection__owner__phone_number",
    )
    autocomplete_fields = ("connection", "media_upload")
    list_select_related = ("connection",)
    list_editable = ("is_active",)
    ordering = ("-created_at",)
    readonly_fields = ("created_display", "updated_display", "executions_count")
    inlines = [KeywordInline, ResponseItemInline, CommentReplyInline, ExecutionInline]

    fieldsets = (
        (_("اطلاعات پایه"), {"fields": ("connection", "name", "is_active")}),
        (_("محرک و تطبیق"), {"fields": ("target_type", "post_media_id", "match_type", "reply_channel")}),
        (
            _("پیام آغازگر دریافت محتوا (کامنت چندپیامه)"),
            {"fields": ("opening_prompt_text", "opening_prompt_button"), "classes": ("collapse",)},
        ),
        (
            _("فالو اجباری (فقط کامنت)"),
            {"fields": ("require_follow", "follow_prompt_text", "follow_prompt_button"), "classes": ("collapse",)},
        ),
        (
            _("فیلدهای خلاصه (سازگاری)"),
            {"fields": ("direct_message_kind", "direct_message_text", "media_upload"), "classes": ("collapse",)},
        ),
        (
            _("تاریخچه"),
            {"fields": ("created_display", "updated_display", "executions_count"), "classes": ("collapse",)},
        ),
    )

    @admin.display(description=_("محرک"), ordering="target_type")
    def target_badge(self, obj):
        palette = {
            "post": ("پست و ریلز", "#2563eb"),
            "story": ("ریپلای استوری", "#d97706"),
            "direct": ("پیام دایرکت", "#db2777"),
        }
        label, color = palette.get(obj.target_type, (obj.target_type, "#52525b"))
        return admin_pill(label, color)

    @admin.display(description=_("کانال پاسخ"), ordering="reply_channel")
    def channel_badge(self, obj):
        palette = {
            "comment": ("پاسخ کامنت", "#15803d"),
            "direct": ("دایرکت", "#7c3aed"),
            "both": ("کامنت + دایرکت", "#0284c7"),
        }
        label, color = palette.get(obj.reply_channel, (obj.reply_channel, "#52525b"))
        return admin_pill(label, color)

    @admin.display(description=_("فعال‌سازها"))
    def keywords_display(self, obj):
        if not obj.pk:
            return "—"
        if obj.match_type == Automation.MatchType.ANY:
            return admin_pill("هر متنی", "#d97706")
        keywords = list(obj.keywords.values_list("value", flat=True)[:3])
        return " · ".join(keywords) if keywords else "—"

    @admin.display(description=_("تعداد اجرا"))
    def executions_count(self, obj):
        return obj.executions.count() if obj.pk else 0


@admin.register(AutomationResponseItem)
class AutomationResponseItemAdmin(WindirectBaseAdmin):
    """مدیریت آیتم‌های مرتب‌شدهٔ پاسخ دایرکت."""

    list_display = (
        "id",
        "automation",
        "position",
        "kind",
        "short_text",
        "media_upload",
        "showcase",
        "conversation_form",
        "created_display",
    )
    list_filter = ("kind", ("created_at", JDateFieldListFilter))
    search_fields = ("automation__name", "text")
    autocomplete_fields = ("automation", "media_upload", "showcase", "conversation_form")
    list_select_related = ("automation", "media_upload", "showcase", "conversation_form")
    ordering = ("automation", "position", "pk")
    readonly_fields = ("created_display",)

    @admin.display(description=_("خلاصه متن"))
    def short_text(self, obj):
        if not obj.text:
            return "—"
        return obj.text[:60] + ("…" if len(obj.text) > 60 else "")


@admin.register(AutomationKeyword)
class AutomationKeywordAdmin(WindirectBaseAdmin):
    list_display = ("id", "value", "automation", "created_display")
    list_filter = (("created_at", JDateFieldListFilter),)
    search_fields = ("value", "automation__name", "automation__connection__username")
    autocomplete_fields = ("automation",)
    list_select_related = ("automation",)
    ordering = ("-created_at",)
    readonly_fields = ("created_display",)


@admin.register(CommentReplyTemplate)
class CommentReplyTemplateAdmin(WindirectBaseAdmin):
    list_display = ("id", "preview", "automation", "created_display")
    list_filter = (("created_at", JDateFieldListFilter),)
    search_fields = ("text", "automation__name", "automation__connection__username")
    autocomplete_fields = ("automation",)
    list_select_related = ("automation",)
    ordering = ("-created_at",)
    readonly_fields = ("created_display",)

    @admin.display(description=_("متن پاسخ"))
    def preview(self, obj):
        return obj.text[:80] + ("…" if len(obj.text) > 80 else "")


@admin.register(IncomingComment)
class IncomingCommentAdmin(ReadOnlyLogAdmin):
    list_display = (
        "id",
        "external_comment_id",
        "connection",
        "customer_username",
        "short_text",
        "executions_count",
        "created_display",
    )
    list_filter = (("created_at", JDateFieldListFilter),)
    search_fields = ("external_comment_id", "media_id", "text", "customer_username", "connection__username")
    autocomplete_fields = ("connection",)
    list_select_related = ("connection",)
    ordering = ("-created_at",)
    readonly_fields = ("created_display",)
    inlines = [EventExecutionInline]

    @admin.display(description=_("متن کامنت"))
    def short_text(self, obj):
        return (obj.text or "")[:55]

    @admin.display(description=_("تعداد اجرا"))
    def executions_count(self, obj):
        return obj.executions.count() if obj.pk else 0


@admin.register(AutomationExecution)
class AutomationExecutionAdmin(ReadOnlyLogAdmin):
    list_display = ("id", "automation", "event", "status_badge", "payload_preview", "created_display")
    list_filter = ("status", ("created_at", JDateFieldListFilter))
    search_fields = ("automation__name", "event__external_comment_id", "event__customer_username")
    autocomplete_fields = ("automation", "event")
    list_select_related = ("automation", "event")
    ordering = ("-created_at",)
    readonly_fields = ("created_display",)

    @admin.display(description=_("وضعیت اجرا"), ordering="status")
    def status_badge(self, obj):
        colors = {
            "simulated": "#2563eb",
            "sent": "#15803d",
            "failed": "#b91c1c",
            "follow_required": "#d97706",
        }
        return admin_pill(obj.get_status_display(), colors.get(obj.status, "#52525b"))

    @admin.display(description=_("خروجی"))
    def payload_preview(self, obj):
        payload = obj.response_payload or {}
        kind = payload.get("kind", "")
        if kind == "text":
            text = payload.get("text", "")
            return text[:60] + ("…" if len(text) > 60 else "")
        if kind in ("image", "video", "audio", "file"):
            return f"[{kind}] {payload.get('url', '')[:50]}"
        if kind == "content_gate":
            return f"[دریافت محتوا] {payload.get('button_text', '')}"
        if kind == "follow_prompt":
            return f"[فالو اجباری] {payload.get('prompt_text', '')[:40]}"
        return "—"


@admin.register(MediaUpload)
class MediaUploadAdmin(WindirectBaseAdmin):
    change_list_template = "admin/automations/mediaupload/change_list.html"
    list_display = ("id", "file_name", "file_kind", "size_display", "status_badge", "created_display")
    list_filter = ("status", "file_kind", ("created_at", JDateFieldListFilter))
    search_fields = ("file_name", "boxapi_file_id", "boxapi_url")
    ordering = ("-created_at",)
    readonly_fields = ("created_display", "attached_at")
    actions = ("delete_selected_from_cloud",)

    @admin.display(description=_("حجم"))
    def size_display(self, obj):
        return obj.get_size_display()

    @admin.display(description=_("وضعیت"), ordering="status")
    def status_badge(self, obj):
        colors = {"pending": "#d97706", "attached": "#15803d", "orphan": "#b91c1c"}
        return admin_pill(obj.get_status_display(), colors.get(obj.status, "#52525b"))

    def get_urls(self):
        custom_urls = [
            path(
                "cleanup-orphans/",
                self.admin_site.admin_view(require_POST(self.cleanup_orphans_view)),
                name="automations_mediaupload_cleanup_orphans",
            ),
        ]
        return custom_urls + super().get_urls()

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context["orphan_cleanup_count"] = get_orphan_media_queryset(
            grace_minutes=ORPHAN_MEDIA_GRACE_MINUTES
        ).count()
        extra_context["orphan_grace_minutes"] = ORPHAN_MEDIA_GRACE_MINUTES
        return super().changelist_view(request, extra_context=extra_context)

    def cleanup_orphans_view(self, request):
        if not self.has_delete_permission(request):
            self.message_user(request, "شما مجوز حذف فایل‌های رسانه را ندارید.", level=messages.ERROR)
            return redirect("admin:automations_mediaupload_changelist")

        res = cleanup_orphan_media_uploads(grace_minutes=ORPHAN_MEDIA_GRACE_MINUTES)
        freed_mb = res["freed_bytes"] / (1024 * 1024)
        if res["checked"] == 0:
            self.message_user(
                request,
                f"هیچ فایل یتیم یا «در انتظار» قدیمی‌تر از {ORPHAN_MEDIA_GRACE_MINUTES} دقیقه یافت نشد.",
                level=messages.INFO,
            )
        elif res["failed"] == 0:
            self.message_user(
                request,
                f"پاک‌سازی با موفقیت انجام شد: {res['deleted']} فایل یتیم از فضای ابری و دیتابیس حذف شد ({freed_mb:.2f} MB آزاد شد).",
                level=messages.SUCCESS,
            )
        else:
            self.message_user(
                request,
                f"{res['deleted']} فایل حذف شد ({freed_mb:.2f} MB)، اما حذف {res['failed']} فایل از فضای ابری ناموفق بود.",
                level=messages.WARNING,
            )
        return redirect("admin:automations_mediaupload_changelist")

    @admin.action(description=_("حذف فایل‌های انتخاب‌شده از فضای ابری و دیتابیس"))
    def delete_selected_from_cloud(self, request, queryset):
        deleted = 0
        failed = 0
        freed_bytes = 0
        for item in queryset:
            if boxapi.delete_file(item.boxapi_file_id):
                freed_bytes += int(item.file_size or 0)
                item.delete()
                deleted += 1
            else:
                failed += 1
        freed_mb = freed_bytes / (1024 * 1024)
        if failed == 0:
            self.message_user(
                request,
                f"{deleted} فایل انتخاب‌شده از فضای ابری و دیتابیس حذف شد ({freed_mb:.2f} MB).",
                level=messages.SUCCESS,
            )
        else:
            self.message_user(
                request,
                f"{deleted} فایل حذف شد ({freed_mb:.2f} MB)، اما {failed} فایل در سرور ابری حذف نشد.",
                level=messages.WARNING,
            )


@admin.register(IncomingDirectMessage)
class IncomingDirectMessageAdmin(ReadOnlyLogAdmin):
    list_display = ("id", "connection", "sender_id", "short_text", "created_display")
    list_filter = (("created_at", JDateFieldListFilter),)
    search_fields = ("external_message_id", "sender_id", "text", "connection__username")
    autocomplete_fields = ("connection",)
    list_select_related = ("connection",)
    ordering = ("-created_at",)
    readonly_fields = ("created_display",)

    @admin.display(description=_("متن پیام"))
    def short_text(self, obj):
        return (obj.text or "")[:60]
