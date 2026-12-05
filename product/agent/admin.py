from django.contrib import admin
from django.utils.html import format_html
from .models import CustomAgent, AgentMembership


class AgentMembershipInline(admin.TabularInline):
    model = AgentMembership
    extra = 1
    autocomplete_fields = ('user',)
    fields = ('user', 'access_level', 'created_at')
    readonly_fields = ('created_at',)


@admin.register(CustomAgent)
class CustomAgentAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'slug',
        'agent_key',
        'platform',
        'status',
        'members_count',
        'is_active',
        'panel_link',
    )
    list_filter = ('platform', 'status', 'agent_key', 'is_active')
    search_fields = ('title', 'slug', 'subtitle', 'description')
    prepopulated_fields = {'slug': ('title',)}
    inlines = [AgentMembershipInline]
    fieldsets = (
        ('مشخصات کلی ایجنت', {
            'fields': ('title', 'subtitle', 'slug', 'agent_key', 'platform', 'status', 'is_active', 'bot_link', 'description')
        }),
        ('تنظیمات اتصال API به n8n', {
            'fields': ('n8n_dashboard_url', 'n8n_review_url', 'n8n_delete_url', 'n8n_media_url', 'n8n_api_key', 'cache_ttl_seconds'),
            'description': 'آدرس Production وب‌هوک‌های ورک‌فلو API در n8n و کلید X-API-Key را اینجا وارد کنید.'
        }),
    )

    @admin.display(description='تعداد کاربران مجاز')
    def members_count(self, obj):
        return obj.memberships.count()

    @admin.display(description='مشاهده پنل')
    def panel_link(self, obj):
        return format_html('<a href="{}" target="_blank">باز کردن داشبورد ↗</a>', obj.get_absolute_url())


@admin.register(AgentMembership)
class AgentMembershipAdmin(admin.ModelAdmin):
    list_display = ('user', 'agent', 'access_level', 'created_at')
    list_filter = ('access_level', 'agent')
    search_fields = ('user__phone_number', 'user__nickname', 'agent__title')
    autocomplete_fields = ('user', 'agent')
