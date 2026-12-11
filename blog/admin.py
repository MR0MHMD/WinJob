from django.contrib import admin
from django.utils.html import format_html

from core.utils.admin_utils import format_datetime
from .models import BlogCategory, BlogTags, Post, PostComments, PostMedia


class PostMediaInline(admin.TabularInline):
    model = PostMedia
    extra = 1
    fields = ("file", "alt_text", "markdown_preview")
    readonly_fields = ("markdown_preview",)

    def markdown_preview(self, obj):
        if not obj or not obj.pk or not obj.file:
            return "پس از ذخیره، کد مارک‌داون نمایش داده می‌شود."
        return format_html(
            '<code style="direction:ltr;display:inline-block;user-select:all;">{}</code>',
            obj.markdown_snippet,
        )

    markdown_preview.short_description = "کد آماده Markdown"


class PostCommentsInline(admin.TabularInline):
    model = PostComments
    extra = 0
    fields = ("user", "content", "parent_comment", "is_active")
    readonly_fields = ("user", "content", "parent_comment")


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "category",
        "status",
        "is_featured",
        "read_time",
        "views_count",
        "formatted_created_at",
    )
    list_filter = ("status", "is_featured", "category", "created_at")
    search_fields = ("title", "slug", "excerpt", "content")
    prepopulated_fields = {"slug": ("title",)}
    filter_horizontal = ("tags",)
    readonly_fields = ("views_count", "formatted_created_at", "formatted_updated_at")
    inlines = [PostMediaInline, PostCommentsInline]

    def formatted_created_at(self, obj):
        return format_datetime(obj.created_at)

    def formatted_updated_at(self, obj):
        return format_datetime(obj.updated_at)

    formatted_created_at.short_description = "تاریخ انتشار"
    formatted_updated_at.short_description = "آخرین ویرایش"


@admin.register(PostComments)
class PostCommentsAdmin(admin.ModelAdmin):
    list_display = ("post", "user", "is_active", "formatted_created_at", "parent_comment")
    list_filter = ("is_active", "created_at", "post")
    search_fields = ("content",)
    list_editable = ("is_active",)
    readonly_fields = ("formatted_created_at",)

    def formatted_created_at(self, obj):
        return format_datetime(obj.created_at)

    formatted_created_at.short_description = "تاریخ ثبت"


@admin.register(BlogCategory)
class BlogCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "icon", "order")
    list_editable = ("order",)
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(BlogTags)
class BlogTagsAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
