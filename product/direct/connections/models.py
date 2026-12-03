"""مدل اتصال رسمی حساب‌های اینستاگرام در وین دایرکت با پشتیبانی از دسته‌بندی فالوور."""

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django_jalali.db import models as jmodels

from payment.constants import WINDIRECT_FOLLOWER_PRO_THRESHOLD


class InstagramConnection(models.Model):
    """حساب اینستاگرامی که مالک آن برای وین دایرکت ثبت می‌کند."""

    class Status(models.TextChoices):
        SIMULATED = "simulated", _("آزمایشی")
        DISCONNECTED = "disconnected", _("قطع شده")
        CONNECTED = "connected", _("متصل")

    class FollowerTier(models.TextChoices):
        ECONOMY = "economy", _("اقتصادی (تا ۳۰ هزار فالوور)")
        PRO = "pro", _("حرفه‌ای (بالای ۳۰ هزار فالوور)")

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="windirect_connections",
        verbose_name=_("مالک حساب"),
    )

    username = models.CharField(_("نام کاربری اینستاگرام"), max_length=100)

    instagram_user_id = models.CharField(
        _("شناسه رسمی حساب اینستاگرام"),
        max_length=100,
        unique=True,
        null=True,
        blank=True,
    )

    status = models.CharField(
        _("وضعیت اتصال"),
        max_length=20,
        choices=Status.choices,
        default=Status.CONNECTED,
    )

    # ==================== اطلاعات فالوور و دسته پیج ====================
    followers_count = models.PositiveIntegerField(
        _("تعداد فالوور"),
        null=True,
        blank=True,
    )
    media_count = models.PositiveIntegerField(
        _("تعداد پست‌ها"),
        null=True,
        blank=True,
    )
    follower_tier = models.CharField(
        _("دسته فالوور"),
        max_length=15,
        choices=FollowerTier.choices,
        blank=True,
        default="",
    )
    followers_synced_at = jmodels.jDateTimeField(
        _("آخرین همگام‌سازی پروفایل"),
        null=True,
        blank=True,
    )

    # ==================== فیلدهای توکن ====================
    access_token = models.TextField(
        _("توکن دسترسی"),
        blank=True,
        default="",
        help_text=_("توکن بلندمدت (۶۰ روزه) اینستاگرام"),
    )

    token_expires_at = jmodels.jDateTimeField(
        _("انقضای توکن"),
        null=True,
        blank=True,
        help_text=_("زمانی که توکن منقضی می‌شود"),
    )

    token_refreshed_at = jmodels.jDateTimeField(
        _("آخرین تازه‌سازی توکن"),
        null=True,
        blank=True,
        help_text=_("زمانی که توکن آخرین بار تازه شد"),
    )

    # ==================== متادیتا ====================
    profile_picture = models.ImageField(
        _("تصویر پروفایل"),
        upload_to="product/direct/avatars/",
        null=True,
        blank=True,
    )

    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)
    updated_at = jmodels.jDateTimeField(_("تاریخ ویرایش"), auto_now=True)

    class Meta:
        db_table = "windirect_instagramconnection"
        verbose_name = _("حساب اینستاگرام")
        verbose_name_plural = _("حساب های اینستاگرام")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["owner", "status"]),
            models.Index(fields=["token_expires_at"]),
        ]

    def __str__(self):
        return f"@{self.username} ({self.get_status_display()})"

    @property
    def computed_follower_tier(self) -> str:
        """بر اساس تعداد فالوور (تا ۳۰٬۰۰۰ اقتصادی و از ۳۰٬۰۰۱ به بالا حرفه‌ای) دسته را برمی‌گرداند."""
        if self.followers_count is not None:
            return (
                self.FollowerTier.PRO
                if self.followers_count > WINDIRECT_FOLLOWER_PRO_THRESHOLD
                else self.FollowerTier.ECONOMY
            )
        return self.follower_tier or self.FollowerTier.ECONOMY

    # ==================== متدهای کمکی وضعیت توکن ====================

    def _expires_at_gregorian(self):
        """تاریخ انقضا را به datetime میلادی aware تبدیل می‌کند (سازگار با jDateTimeField)."""
        value = self.token_expires_at
        if not value:
            return None
        if hasattr(value, "togregorian"):
            value = value.togregorian()
        if timezone.is_naive(value):
            value = timezone.make_aware(value)
        return value

    @property
    def token_days_left(self):
        """تعداد روز باقی‌مانده تا انقضای توکن؛ اگر تاریخ ثبت نشده باشد None برمی‌گرداند."""
        exp = self._expires_at_gregorian()
        if exp is None:
            return None
        delta = exp - timezone.now()
        return max(delta.days, 0) if delta.total_seconds() > 0 else 0

    @property
    def token_status(self) -> str:
        exp = self._expires_at_gregorian()
        if exp is None:
            return "unknown"
        now = timezone.now()
        if exp <= now:
            return "expired"
        if exp <= now + timedelta(days=7):
            return "expiring"
        return "ok"

    @property
    def is_token_expired(self) -> bool:
        return self.token_status in ("expired", "expiring")

    @property
    def is_official_connection(self) -> bool:
        return bool(
            self.status == self.Status.CONNECTED
            and self.instagram_user_id
            and not self.instagram_user_id.startswith("sim_")
        )
