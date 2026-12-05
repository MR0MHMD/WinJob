from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _


class CustomAgent(models.Model):
    """
    شناسنامه و تنظیمات اتصال هر ربات/ایجنت اختصاصی به n8n.
    دیتای عملیاتی هر ایجنت کاملاً در n8n نگهداری می‌شود و جنگو صرفاً
    لایه نمایش، مانیتورینگ و مدیریت امن است.
    """

    class Platform(models.TextChoices):
        BALE = 'bale', _('بله')
        TELEGRAM = 'telegram', _('تلگرام')
        EITA = 'eitaa', _('ایتا')
        WEB = 'web', _('وب / API')
        MULTI = 'multi', _('چندپیام‌رسانی')

    class Status(models.TextChoices):
        ACTIVE = 'active', _('فعال و آنلاین')
        PAUSED = 'paused', _('متوقف‌شده')
        DEVELOPMENT = 'development', _('در حال توسعه')

    class AgentKey(models.TextChoices):
        ZIRE_DERAKHTAN = 'zire_derakhtan', _('سریال زیر درختان شهر (خاطرات بله)')

    title = models.CharField(_('عنوان ایجنت'), max_length=160)
    subtitle = models.CharField(_('زیرعنوان کوتاه'), max_length=200, blank=True, default='')
    slug = models.SlugField(_('شناسه آدرس (Slug)'), max_length=100, unique=True, allow_unicode=False)
    agent_key = models.CharField(
        _('نوع پلاگین نمایشی'),
        max_length=64,
        choices=AgentKey.choices,
        default=AgentKey.ZIRE_DERAKHTAN,
        help_text=_('مشخص می‌کند کدام پوشه پلاگین زیر product/agent/agents/ این ایجنت را رندر کند.'),
    )
    platform = models.CharField(_('پلتفرم'), max_length=20, choices=Platform.choices, default=Platform.BALE)
    status = models.CharField(_('وضعیت'), max_length=20, choices=Status.choices, default=Status.ACTIVE)
    description = models.TextField(_('توضیحات ایجنت'), blank=True, default='')
    bot_link = models.URLField(_('لینک مستقیم ربات'), blank=True, default='', help_text='مثلاً https://ble.ir/your_bot')

    # --- تنظیمات اتصال API به n8n ---
    n8n_dashboard_url = models.URLField(
        _('آدرس وب‌هوک داشبورد (GET)'),
        help_text='مثلاً https://n8n.winjob.ir/webhook/api/zire-derakhtan/dashboard',
    )
    n8n_review_url = models.URLField(
        _('آدرس وب‌هوک تغییر وضعیت (POST)'),
        blank=True,
        default='',
        help_text='مثلاً https://n8n.winjob.ir/webhook/api/zire-derakhtan/review',
    )
    n8n_delete_url = models.URLField(
        _('آدرس وب‌هوک حذف رکورد (POST)'),
        blank=True,
        default='',
        help_text='مثلاً https://n8n.winjob.ir/webhook/api/zire-derakhtan/delete',
    )
    n8n_media_url = models.URLField(
        _('آدرس وب‌هوک پروکسی مدیا (GET)'),
        blank=True,
        default='',
        help_text='مثلاً https://n8n.winjob.ir/webhook/api/zire-derakhtan/media',
    )
    n8n_api_key = models.CharField(
        _('کلید امنیتی API (X-API-Key)'),
        max_length=255,
        help_text=_('باید دقیقاً برابر expected_api_key در ورک‌فلو API n8n باشد.'),
    )
    cache_ttl_seconds = models.PositiveIntegerField(
        _('مدت کش داشبورد (ثانیه)'),
        default=30,
        help_text=_('برای جلوگیری از فشار به n8n در رفرش‌های پی‌درپی؛ ۰ یعنی بدون کش.'),
    )

    is_active = models.BooleanField(_('فعال در سیستم'), default=True)
    created_at = models.DateTimeField(_('تاریخ ایجاد'), auto_now_add=True)
    updated_at = models.DateTimeField(_('آخرین ویرایش'), auto_now=True)

    class Meta:
        verbose_name = _('ایجنت اختصاصی')
        verbose_name_plural = _('ایجنت‌های اختصاصی')
        ordering = ('-created_at',)

    def __str__(self):
        return f"{self.title} ({self.get_platform_display()})"

    def get_absolute_url(self):
        return reverse('agent:detail', kwargs={'slug': self.slug})


class AgentMembership(models.Model):
    """
    تخصیص کاربران مجاز به هر ایجنت از پنل ادمین.
    مدیرعامل (CEO) و توسعه‌دهنده (DEVELOPER) بدون نیاز به عضویت به همه ایجنت‌ها دسترسی کامل دارند.
    """

    class AccessLevel(models.TextChoices):
        VIEWER = 'viewer', _('مشاهده‌گر (فقط نمایش)')
        MANAGER = 'manager', _('مدیر ایجنت (تغییر وضعیت و حذف)')

    agent = models.ForeignKey(
        CustomAgent,
        on_delete=models.CASCADE,
        related_name='memberships',
        verbose_name=_('ایجنت'),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='agent_memberships',
        verbose_name=_('کاربر مجاز'),
    )
    access_level = models.CharField(
        _('سطح دسترسی'),
        max_length=20,
        choices=AccessLevel.choices,
        default=AccessLevel.MANAGER,
    )
    created_at = models.DateTimeField(_('تاریخ تخصیص'), auto_now_add=True)

    class Meta:
        verbose_name = _('دسترسی کاربر به ایجنت')
        verbose_name_plural = _('دسترسی کاربران به ایجنت‌ها')
        unique_together = ('agent', 'user')

    def __str__(self):
        return f"{self.user} → {self.agent.title} ({self.get_access_level_display()})"
