"""مدل‌های اپ اشتراک وین فوروارد — پلن‌ها، حساب اشتراک، دسترسی پلتفرم‌ها، سفارش‌ها، کد معرف ۵ رقمی و افیلیت."""

import secrets

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django_jalali.db import models as jmodels


FORWARD_PLATFORMS = (
    ("bale", "بله"),
    ("eitaa", "ایتا"),
    ("rubika", "روبیکا"),
    ("telegram", "تلگرام"),
    ("soroush", "سروش‌پلاس"),
)

FORWARD_PLATFORM_SLUGS = tuple(slug for slug, _ in FORWARD_PLATFORMS)
FORWARD_PLATFORM_LABELS = dict(FORWARD_PLATFORMS)


class ForwardSubscriptionPlan(models.Model):
    """تعریف پلن‌های اشتراک وین فوروارد (رایگان و بسته‌های توکن)."""

    code = models.SlugField(_("کد پلن"), max_length=40, unique=True)
    name = models.CharField(_("نام پلن"), max_length=100)
    description = models.TextField(_("توضیحات"), blank=True)
    duration_days = models.PositiveSmallIntegerField(_("مدت اعتبار (روز)"), default=30)
    price_per_platform = models.PositiveBigIntegerField(
        _("قیمت بسته (تومان)"),
        default=0,
        help_text=_("قیمت نهایی بسته توکن به تومان (برای هدیه رایگان مقدار ۰ ثبت شود)."),
    )
    tokens_amount = models.PositiveIntegerField(
        _("تعداد توکن بسته"),
        default=0,
        help_text=_("تعداد توکنی که پس از خرید این بسته به کیف توکن کاربر اضافه می‌شود."),
    )
    discount_percent = models.PositiveSmallIntegerField(
        _("درصد تخفیف نمایشی"),
        default=0,
    )
    is_trial = models.BooleanField(_("دوره رایگان یک‌بارمصرف"), default=False)
    is_active = models.BooleanField(_("فعال برای فروش"), default=True)
    is_featured = models.BooleanField(_("پیشنهادی"), default=False)
    position = models.PositiveSmallIntegerField(_("ترتیب نمایش"), default=1)
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)
    updated_at = jmodels.jDateTimeField(_("تاریخ ویرایش"), auto_now=True)

    class Meta:
        verbose_name = _("پلن اشتراک وین فوروارد")
        verbose_name_plural = _("پلن‌های اشتراک وین فوروارد")
        ordering = ["position", "duration_days", "pk"]

    def __str__(self) -> str:
        """نمایش خوانای نام و مدت پلن در ادمین و قالب‌ها."""
        if self.tokens_amount:
            return f"{self.name} ({self.tokens_amount:,} توکن)"
        return f"{self.name} ({self.duration_days} روز)"

    def clean(self) -> None:
        """اعتبارسنجی هم‌خوانی قیمت پلن با وضعیت رایگان یا پولی بودن آن."""
        super().clean()
        if self.is_trial and self.price_per_platform != 0:
            raise ValidationError({"price_per_platform": _("قیمت پلن رایگان باید صفر باشد.")})
        if not self.is_trial and self.is_active and self.price_per_platform <= 0:
            raise ValidationError({"price_per_platform": _("قیمت پلن پولی باید بزرگ‌تر از صفر باشد.")})


class ForwardReferralCode(models.Model):
    """کد معرف ۵ رقمی ۳ سطحی وین فوروارد: شریک تجاری، بازاریاب زیرمجموعه و مشتری عادی."""

    class Role(models.TextChoices):
        CUSTOMER = "customer", _("مشتری")
        PARTNER = "partner", _("شریک تجاری (بازاریاب اصلی)")
        MARKETER = "marketer", _("بازاریاب زیرمجموعه")

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="winforward_referral_code",
        verbose_name=_("صاحب کد"),
    )
    code = models.CharField(
        _("کد معرف"),
        max_length=5,
        unique=True,
        blank=True,
        help_text=_("دقیقاً ۵ رقم عددی؛ در صورت خالی گذاشتن، به‌صورت خودکار ساخته می‌شود."),
        validators=[
            RegexValidator(
                r"^\d{5}$", "کد معرف باید دقیقاً یک عدد ۵ رقمی (مثلاً 48291) باشد."
            )
        ],
    )
    role = models.CharField(
        _("نقش کد معرف"),
        max_length=15,
        choices=Role.choices,
        default=Role.CUSTOMER,
    )
    parent_partner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="winforward_sub_marketers",
        verbose_name=_("شریک تجاری بالادستی"),
        help_text=_("فقط برای بازاریاب‌های زیرمجموعه مقداردهی می‌شود."),
    )
    is_active = models.BooleanField(_("فعال"), default=True)
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)

    class Meta:
        verbose_name = _("کد معرف وین فوروارد")
        verbose_name_plural = _("کدهای معرف وین فوروارد")
        ordering = ["-pk"]

    def clean(self) -> None:
        super().clean()
        if self.role == self.Role.MARKETER and not self.parent_partner_id:
            raise ValidationError({"parent_partner": _("برای بازاریاب زیرمجموعه تعیین شریک تجاری بالادستی الزامی است.")})
        if self.role == self.Role.MARKETER and self.parent_partner_id == self.owner_id:
            raise ValidationError({"parent_partner": _("کاربر نمی‌تواند شریک تجاری بالادستی خودش باشد.")})
        if self.role != self.Role.MARKETER and self.parent_partner_id:
            self.parent_partner = None

    @classmethod
    def generate_unique_code(cls) -> str:
        """تولید کد عددی تصادفی دقیقاً ۵ رقمی یکتا (۱۰۰۰۰ تا ۹۹۹۹۹) با بررسی عدم تکرار."""
        for _ in range(300):
            candidate = str(secrets.randbelow(90000) + 10000)
            if not cls.objects.filter(code=candidate).exists():
                return candidate
        raise RuntimeError("ظرفیت کدهای معرف ۵ رقمی وین فوروارد تکمیل شده یا تولید کد یکتا با خطا مواجه شد.")

    def save(self, *args, **kwargs) -> None:
        raw = (self.code or "").strip().translate(
            str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
        )
        if not raw:
            self.code = self.generate_unique_code()
        else:
            if len(raw) != 5 or not raw.isdigit():
                raise ValidationError({"code": _("کد معرف باید دقیقاً یک عدد ۵ رقمی باشد.")})
            self.code = raw
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.code} ({self.get_role_display()})"


class ForwardSubscriptionAccount(models.Model):
    """حساب اشتراک و کیف توکن کاربر در وین فوروارد به همراه انتساب مادام‌العمر شبکه بازاریابی."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="forward_subscription_account",
        verbose_name=_("کاربر"),
    )
    token_balance = models.PositiveBigIntegerField(
        _("موجودی توکن فعلی"),
        default=0,
        help_text=_("موجودی قابل ویرایش توکن کاربر (بدون تاریخ انقضا؛ تغییر مستقیم از ادمین در تاریخچه ثبت می‌شود)."),
    )
    total_tokens_earned = models.PositiveBigIntegerField(_("مجموع توکن‌های دریافتی"), default=0)
    total_tokens_spent = models.PositiveBigIntegerField(_("مجموع توکن‌های مصرف‌شده"), default=0)
    trial_used_at = jmodels.jDateTimeField(_("زمان دریافت هدیه رایگان اولیه"), null=True, blank=True)
    first_paid_at = jmodels.jDateTimeField(_("زمان اولین خرید بسته توکن"), null=True, blank=True)

    # انتساب مادام‌العمر شبکه بازاریابی (فقط از جذب مستقیم با کد شریک تجاری یا بازاریاب — سقف ۱ نسل)
    acquired_by_partner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="winforward_acquired_accounts",
        verbose_name=_("شریک تجاری جذب‌کننده (مادام‌العمر)"),
    )
    acquired_by_marketer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="winforward_marketer_accounts",
        verbose_name=_("بازاریاب زیرمجموعه جذب‌کننده"),
    )
    acquired_via_referral = models.ForeignKey(
        ForwardReferralCode,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acquired_accounts",
        verbose_name=_("کد معرف جذب اولیه"),
    )
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)

    class Meta:
        verbose_name = _("حساب اشتراک وین فوروارد")
        verbose_name_plural = _("حساب‌های اشتراک وین فوروارد")
        ordering = ["-pk"]

    def __str__(self) -> str:
        """نمایش خوانای حساب اشتراک کاربر."""
        return str(self.user)

    @property
    def can_use_trial(self) -> bool:
        """بررسی مجاز بودن کاربر برای دریافت هدیه توکن رایگان اولیه."""
        return self.trial_used_at is None


class ForwardPlatformAccess(models.Model):
    """دسترسی فعال و تاریخ انقضای هر پلتفرم برای کاربر در وین فوروارد."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="forward_platform_accesses",
        verbose_name=_("کاربر"),
    )
    platform_slug = models.CharField(
        _("پلتفرم"),
        max_length=20,
        choices=FORWARD_PLATFORMS,
        db_index=True,
    )
    plan = models.ForeignKey(
        ForwardSubscriptionPlan,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="platform_accesses",
        verbose_name=_("آخرین پلن"),
    )
    started_at = jmodels.jDateTimeField(_("شروع اشتراک"), default=timezone.now)
    expires_at = jmodels.jDateTimeField(_("پایان اشتراک"), db_index=True)
    is_active = models.BooleanField(_("فعال"), default=True)
    updated_at = jmodels.jDateTimeField(_("آخرین بروزرسانی"), auto_now=True)

    class Meta:
        verbose_name = _("دسترسی پلتفرم وین فوروارد")
        verbose_name_plural = _("دسترسی پلتفرم‌های وین فوروارد")
        ordering = ["platform_slug"]
        constraints = [
            models.UniqueConstraint(fields=["user", "platform_slug"], name="unique_forward_user_platform_access"),
        ]

    def __str__(self) -> str:
        """نمایش خوانای وضعیت دسترسی پلتفرم کاربر."""
        return f"{self.user} — {self.get_platform_slug_display()} (تا {self.expires_at})"

    @property
    def is_valid(self) -> bool:
        """بررسی فعال و منقضی‌نشدن دسترسی پلتفرم در لحظه فعلی."""
        return bool(self.is_active and self.expires_at and self.expires_at > timezone.now())

    @property
    def remaining_days(self) -> int:
        """محاسبه تعداد روزهای باقی‌مانده از اشتراک این پلتفرم."""
        if not self.is_valid:
            return 0
        delta = self.expires_at - timezone.now()
        return max(1, delta.days + (1 if delta.seconds > 0 else 0))


class ForwardSubscriptionOrder(models.Model):
    """سفارش خرید بسته توکن وین فوروارد با پشتیبانی از کد معرف و توکن‌های هدیه."""

    class OrderKind(models.TextChoices):
        NEW = "new", _("خرید جدید")
        RENEW = "renew", _("تمدید اشتراک")
        ADD_PLATFORM = "add_platform", _("افزودن پلتفرم در میانه دوره")

    class Status(models.TextChoices):
        PENDING = "pending", _("در انتظار پرداخت")
        PAID = "paid", _("پرداخت‌شده")
        CANCELLED = "cancelled", _("لغوشده")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="forward_subscription_orders",
        verbose_name=_("کاربر"),
    )
    plan = models.ForeignKey(
        ForwardSubscriptionPlan,
        on_delete=models.PROTECT,
        related_name="orders",
        verbose_name=_("پلن"),
    )
    order_kind = models.CharField(
        _("نوع سفارش"),
        max_length=20,
        choices=OrderKind.choices,
        default=OrderKind.NEW,
    )
    platforms = models.JSONField(
        _("پلتفرم‌های انتخاب‌شده"),
        default=list,
        help_text=_("لیست slug پلتفرم‌های انتخاب‌شده (مثلاً ['bale', 'eitaa'])."),
    )
    duration_days = models.PositiveSmallIntegerField(_("مدت اعمال‌شده (روز)"), default=0)
    tokens_amount = models.PositiveIntegerField(_("تعداد توکن سفارش"), default=0)
    price_per_platform = models.PositiveBigIntegerField(_("مبلغ واحد هر پلتفرم (تومان)"), default=0)
    subtotal_amount = models.PositiveBigIntegerField(_("جمع پایه (تومان)"), default=0)
    vat_amount = models.PositiveBigIntegerField(_("مالیات (تومان)"), default=0)
    total_amount = models.PositiveBigIntegerField(_("مبلغ قابل پرداخت (تومان)"), default=0)
    referral = models.ForeignKey(
        ForwardReferralCode,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="orders",
        verbose_name=_("کد معرف"),
    )
    buyer_gift_tokens = models.PositiveIntegerField(_("توکن هدیه خریدار (+۱۰٪)"), default=0)
    referrer_gift_tokens = models.PositiveIntegerField(_("توکن هدیه صاحب کد (+۵٪)"), default=0)
    status = models.CharField(
        _("وضعیت"),
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    paid_at = jmodels.jDateTimeField(_("زمان پرداخت"), null=True, blank=True)
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)

    class Meta:
        verbose_name = _("سفارش اشتراک وین فوروارد")
        verbose_name_plural = _("سفارش‌های اشتراک وین فوروارد")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        """نمایش خوانای سفارش اشتراک برای ادمین و قالب‌ها."""
        return f"سفارش #{self.pk} — {self.plan.name} ({self.get_status_display()})"

    @property
    def selected_platforms(self) -> list[str]:
        """سازگاری با نام selected_platforms برای برگرداندن لیست اسلاگ پلتفرم‌ها."""
        return list(self.platforms or [])

    @property
    def platforms_count(self) -> int:
        """تعداد پلتفرم‌های انتخاب‌شده در این سفارش."""
        return len(self.platforms or [])

    @property
    def unit_price(self) -> int:
        """مبلغ واحد هر پلتفرم در این سفارش (معادل price_per_platform)."""
        return int(self.price_per_platform or 0)

    @property
    def platform_labels(self) -> list[str]:
        """تبدیل لیست slugهای پلتفرم به نام فارسی خوانا."""
        return [FORWARD_PLATFORM_LABELS.get(slug, slug) for slug in (self.platforms or [])]


class ForwardTokenTransaction(models.Model):
    """دفترکل تراکنش‌های افزایش، هدیه، هدیه کد معرف، مصرف ارسال و ویرایش دستی ادمین روی توکن‌های کاربر."""

    class TxType(models.TextChoices):
        GIFT = "gift", _("هدیه رایگان اولیه")
        PURCHASE = "purchase", _("خرید بسته توکن")
        REFERRAL_BONUS = "referral_bonus", _("هدیه کد معرف")
        SPEND = "spend", _("مصرف ارسال پیام")
        ADMIN_ADJUST = "admin_adjust", _("ویرایش دستی ادمین")
        REFUND = "refund", _("بازگشت توکن")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="forward_token_transactions",
        verbose_name=_("کاربر"),
    )
    tx_type = models.CharField(_("نوع تراکنش"), max_length=20, choices=TxType.choices, db_index=True)
    amount = models.BigIntegerField(_("مقدار تغییر (مثبت/منفی)"))
    balance_after = models.PositiveBigIntegerField(_("موجودی پس از تراکنش"), default=0)
    description = models.CharField(_("شرح تراکنش"), max_length=255, blank=True)
    broadcast_job_id = models.PositiveIntegerField(_("شناسه ارسال مرتبط"), null=True, blank=True, db_index=True)
    created_at = jmodels.jDateTimeField(_("زمان ثبت"), auto_now_add=True)

    class Meta:
        verbose_name = _("تراکنش توکن وین فوروارد")
        verbose_name_plural = _("تراکنش‌های توکن وین فوروارد")
        ordering = ["-created_at", "-pk"]

    def __str__(self) -> str:
        sign = "+" if self.amount >= 0 else ""
        return f"{self.user} | {sign}{self.amount} توکن ({self.get_tx_type_display()})"


class ForwardReferralRedemption(models.Model):
    """ثبت استفاده موفق از کد معرف وین فوروارد (هر خریدار از هر کد فقط یک‌بار می‌تواند استفاده کند)."""

    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="winforward_referral_redemptions",
        verbose_name=_("خریدار"),
    )
    referral = models.ForeignKey(
        ForwardReferralCode,
        on_delete=models.PROTECT,
        related_name="redemptions",
        verbose_name=_("کد معرف"),
    )
    order = models.OneToOneField(
        ForwardSubscriptionOrder,
        on_delete=models.PROTECT,
        related_name="referral_redemption",
        verbose_name=_("سفارش موفق"),
    )
    buyer_tokens = models.PositiveIntegerField(_("توکن هدیه خریدار (+۱۰٪)"), default=0)
    owner_tokens = models.PositiveIntegerField(_("توکن هدیه صاحب کد (+۵٪)"), default=0)
    created_at = jmodels.jDateTimeField(_("تاریخ ثبت"), auto_now_add=True)

    class Meta:
        verbose_name = _("استفاده موفق از کد معرف وین فوروارد")
        verbose_name_plural = _("استفاده‌های موفق از کد معرف وین فوروارد")
        ordering = ["-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["buyer", "referral"],
                name="wf_buyer_referral_once",
            )
        ]

    def __str__(self) -> str:
        return f"{self.buyer} — {self.referral} (+{self.buyer_tokens:,} / +{self.owner_tokens:,} توکن)"


class ForwardAffiliateCommission(models.Model):
    """دفترکل کامل تسهیم درآمد ۵ حالته و خریدهای مادام‌العمر وین فوروارد (۱۰٪ نگهداری + ۹۰٪ سود خالص)."""

    class Scenario(models.TextChoices):
        ORGANIC = "organic", _("خرید مستقیم (بدون کد معرف)")
        CUSTOMER_ORGANIC = "customer_organic", _("کد معرف مشتری مستقیم")
        PARTNER_DIRECT = "partner_direct", _("کد معرف شریک تجاری")
        MARKETER_SUB = "marketer_sub", _("کد معرف بازاریاب زیرمجموعه")
        CUSTOMER_FROM_NETWORK = "customer_from_network", _("کد معرف مشتری جذب‌شده (نسل ۱)")
        LIFETIME_RENEWAL = "lifetime_renewal", _("خرید بعدی مادام‌العمر مشتری جذب‌شده")

    order = models.OneToOneField(
        ForwardSubscriptionOrder,
        on_delete=models.PROTECT,
        related_name="affiliate_commission",
        verbose_name=_("سفارش توکن"),
    )
    invoice_id = models.PositiveBigIntegerField(_("شناسه فاکتور"), null=True, blank=True)
    scenario = models.CharField(
        _("سناریوی تسهیم"),
        max_length=30,
        choices=Scenario.choices,
        default=Scenario.ORGANIC,
    )
    net_amount = models.PositiveBigIntegerField(_("مبلغ خالص بدون مالیات (تومان)"), default=0)
    server_maintenance = models.PositiveBigIntegerField(_("نگهداری سیستم ۱۰٪ (تومان)"), default=0)
    net_profit = models.PositiveBigIntegerField(_("سود خالص قابل تقسیم ۹۰٪ (تومان)"), default=0)

    ceo_amount = models.PositiveBigIntegerField(_("سهم مدیرعامل"), default=0)
    developer_amount = models.PositiveBigIntegerField(_("سهم توسعه‌دهنده"), default=0)
    partner_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="winforward_partner_commissions",
        verbose_name=_("شریک تجاری"),
    )
    partner_amount = models.PositiveBigIntegerField(_("سهم شریک تجاری"), default=0)
    marketer_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="winforward_marketer_commissions",
        verbose_name=_("بازاریاب زیرمجموعه"),
    )
    marketer_amount = models.PositiveBigIntegerField(_("سهم بازاریاب زیرمجموعه"), default=0)
    paid_out = models.BooleanField(_("واریز به کیف پول انجام شده"), default=False)
    created_at = jmodels.jDateTimeField(_("تاریخ ثبت"), auto_now_add=True)

    class Meta:
        verbose_name = _("تسهیم درآمد وین فوروارد")
        verbose_name_plural = _("تسهیم‌های درآمد وین فوروارد")
        ordering = ["-pk"]
        indexes = [
            models.Index(fields=["partner_user", "created_at"], name="wf_aff_partner_dt"),
            models.Index(fields=["marketer_user", "created_at"], name="wf_aff_marketer_dt"),
        ]

    def __str__(self) -> str:
        return f"تسهیم سفارش #{self.order_id} ({self.get_scenario_display()})"


class ForwardCoupon(models.Model):
    """زیرساخت کد تخفیف وین فوروارد (نگهداری‌شده برای آینده؛ فعلاً در صفحه پرداخت غیرفعال است)."""

    class DiscountType(models.TextChoices):
        PERCENTAGE = "percentage", _("درصدی")
        FIXED = "fixed", _("مبلغ ثابت")

    code = models.CharField(_("کد تخفیف"), max_length=50, unique=True)
    discount_type = models.CharField(
        _("نوع تخفیف"),
        max_length=20,
        choices=DiscountType.choices,
    )
    value = models.DecimalField(_("مقدار"), max_digits=10, decimal_places=2)
    max_uses = models.PositiveIntegerField(_("حداکثر استفاده"), null=True, blank=True)
    used_count = models.PositiveIntegerField(_("تعداد استفاده"), default=0)
    expires_at = jmodels.jDateTimeField(_("تاریخ انقضا"), null=True, blank=True)
    is_active = models.BooleanField(_("فعال"), default=True)
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)
    updated_at = jmodels.jDateTimeField(_("تاریخ ویرایش"), auto_now=True)

    class Meta:
        verbose_name = _("کد تخفیف وین فوروارد (آرشیو)")
        verbose_name_plural = _("کدهای تخفیف وین فوروارد (آرشیو)")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.code

    def calculate_discount(self, base_amount: int) -> int:
        base_amount = int(base_amount)
        if self.discount_type == self.DiscountType.PERCENTAGE:
            discount = int(base_amount * float(self.value) / 100)
        else:
            discount = int(self.value)
        return min(discount, base_amount)
