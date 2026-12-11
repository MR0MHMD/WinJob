import secrets
"""مدل‌های اشتراک پویا (فالوورمحور)، کد معرف ۳ سطحی و دفتر تسهیم بازاریابی وین دایرکت."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django_jalali.db import models as jmodels

from product.direct.constants import TRIAL_DURATION_DAYS


class SubscriptionPlan(models.Model):
    """تعریف پلن پایه/سبد و دورهٔ رایگان."""

    name = models.CharField(_("نام پلن"), max_length=100)
    code = models.SlugField(_("کد پلن"), unique=True)
    description = models.TextField(_("توضیحات"), blank=True)
    level = models.PositiveSmallIntegerField(
        _("سطح پلن"),
        default=1,
        help_text=_("اقتصادی ۱، حرفه‌ای ۲"),
    )
    is_trial = models.BooleanField(_("دورهٔ رایگان یک‌بار مصرف"), default=False)
    smart_comments = models.BooleanField(_("کامنت هوشمند"), default=True)
    smart_direct = models.BooleanField(_("دایرکت هوشمند"), default=True)
    showcases = models.BooleanField(_("ویترین‌ساز"), default=True)
    forms = models.BooleanField(_("فرم‌ساز"), default=True)
    max_pages = models.PositiveSmallIntegerField(
        _("حداکثر پیج"), default=1, validators=[MinValueValidator(1)]
    )
    is_active = models.BooleanField(_("قابل عرضه"), default=True)
    is_featured = models.BooleanField(_("پلن پیشنهادی"), default=False)
    position = models.PositiveSmallIntegerField(_("ترتیب نمایش"), default=1)
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)
    updated_at = jmodels.jDateTimeField(_("تاریخ ویرایش"), auto_now=True)

    class Meta:
        db_table = "windirect_subscriptionplan"
        verbose_name = _("پلن")
        verbose_name_plural = _("پلن ها")
        ordering = ["position", "pk"]

    def __str__(self):
        return self.name

    def capabilities(self):
        """نسخهٔ ثابت امکانات را برای سفارش و دورهٔ دسترسی برمی‌گرداند."""
        return {
            key: getattr(self, key)
            for key in (
                "smart_comments",
                "smart_direct",
                "showcases",
                "forms",
                "max_pages",
                "level",
            )
        }


class SubscriptionOffer(models.Model):
    """دوره‌های یک‌ماهه، سه‌ماهه و سالانه برای پلن‌ها و سبد پویا."""

    class Duration(models.IntegerChoices):
        WEEK = 7, _("یک‌هفته‌ای؛ ۷ روز (رایگان)")
        MONTH = 30, _("یک‌ماهه؛ ۳۰ روز")
        QUARTER = 90, _("سه‌ماهه؛ ۹۰ روز")
        YEAR = 365, _("یک‌ساله؛ ۳۶۵ روز")

    plan = models.ForeignKey(
        SubscriptionPlan,
        on_delete=models.PROTECT,
        related_name="offers",
        verbose_name=_("پلن"),
    )
    duration_days = models.PositiveSmallIntegerField(
        _("مدت"), choices=Duration.choices, default=30
    )
    price = models.PositiveBigIntegerField(_("قیمت پیش از مالیات؛ تومان"), default=0)
    is_active = models.BooleanField(_("قابل فروش"), default=True)
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)
    updated_at = jmodels.jDateTimeField(_("تاریخ ویرایش"), auto_now=True)

    class Meta:
        db_table = "windirect_subscriptionoffer"
        verbose_name = _("اطلاعات پلن")
        verbose_name_plural = _("اطلاعات پلن ها")
        ordering = ["duration_days", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["plan", "duration_days"], name="wd_plan_duration_unique"
            )
        ]

    def clean(self):
        super().clean()
        if self.plan_id:
            if self.plan.is_trial and (self.price != 0 or self.duration_days != TRIAL_DURATION_DAYS):
                raise ValidationError(f"دورهٔ آزمایشی باید {TRIAL_DURATION_DAYS} روزه و با قیمت صفر باشد.")
            if not self.plan.is_trial and self.is_active and self.price <= 0:
                raise ValidationError({"price": "قیمت پلن پولی باید مثبت باشد."})

    def __str__(self):
        return f"{self.plan} — {self.get_duration_days_display()}"


class ReferralCode(models.Model):
    """کد معرف ۳ سطحی وین دایرکت: شریک تجاری، بازاریاب زیرمجموعه و مشتری عادی."""

    class Role(models.TextChoices):
        CUSTOMER = "customer", _("مشتری")
        PARTNER = "partner", _("شریک تجاری (بازاریاب اصلی)")
        MARKETER = "marketer", _("بازاریاب زیرمجموعه")

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="windirect_referral_code",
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
        related_name="windirect_sub_marketers",
        verbose_name=_("شریک تجاری بالادستی"),
        help_text=_("فقط برای بازاریاب‌های زیرمجموعه مقداردهی می‌شود."),
    )
    is_active = models.BooleanField(_("فعال"), default=True)
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)

    class Meta:
        db_table = "windirect_referralcode"
        verbose_name = _("کد معرف")
        verbose_name_plural = _("کد های معرف")
        ordering = ["-pk"]

    def clean(self):
        super().clean()
        if self.role == self.Role.MARKETER and not self.parent_partner_id:
            raise ValidationError({"parent_partner": "برای بازاریاب زیرمجموعه تعیین شریک تجاری بالادستی الزامی است."})
        if self.role == self.Role.MARKETER and self.parent_partner_id == self.owner_id:
            raise ValidationError({"parent_partner": "کاربر نمی‌تواند شریک تجاری بالادستی خودش باشد."})
        if self.role != self.Role.MARKETER and self.parent_partner_id:
            self.parent_partner = None

    @classmethod
    def generate_unique_code(cls) -> str:
        """تولید کد عددی تصادفی دقیقاً ۵ رقمی یکتا (۱۰۰۰۰ تا ۹۹۹۹۹) با بررسی عدم تکرار."""
        for _ in range(300):
            candidate = str(secrets.randbelow(90000) + 10000)
            if not cls.objects.filter(code=candidate).exists():
                return candidate
        raise RuntimeError("ظرفیت کدهای معرف ۵ رقمی تکمیل شده یا تولید کد یکتا با خطا مواجه شد.")

    def save(self, *args, **kwargs):
        raw = (self.code or "").strip().translate(
            str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
        )
        if not raw:
            self.code = self.generate_unique_code()
        else:
            if len(raw) != 5 or not raw.isdigit():
                raise ValidationError({"code": "کد معرف باید دقیقاً یک عدد ۵ رقمی باشد."})
            self.code = raw
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} ({self.get_role_display()})"


class SubscriptionAccount(models.Model):
    """قفل و وضعیت مشترک خریدها، استفادهٔ رایگان، اعتبار هدیه و انتساب بازاریابی یک کاربر."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="windirect_subscription",
        verbose_name=_("کاربر"),
    )
    trial_used_at = jmodels.jDateTimeField(
        _("زمان فعال‌سازی رایگان"), null=True, blank=True
    )
    first_paid_at = jmodels.jDateTimeField(_("اولین خرید موفق"), null=True, blank=True)
    highest_level = models.PositiveSmallIntegerField(
        _("بالاترین سطح خریداری‌شده"), default=0
    )
    banked_gift_days = models.PositiveIntegerField(_("روز هدیهٔ ذخیره‌شده"), default=0)
    revision = models.PositiveIntegerField(_("نسخهٔ وضعیت خرید"), default=0)

    # انتساب مادام‌العمر شبکه بازاریابی (فقط از خرید مستقیم با کد شریک/بازاریاب ثبت می‌شود — ۱ نسل)
    acquired_by_partner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="windirect_acquired_accounts",
        verbose_name=_("شریک تجاری جذب‌کننده (مادام‌العمر)"),
    )
    acquired_by_marketer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="windirect_marketer_accounts",
        verbose_name=_("بازاریاب زیرمجموعه جذب‌کننده"),
    )
    acquired_via_referral = models.ForeignKey(
        ReferralCode,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acquired_accounts",
        verbose_name=_("کد معرف جذب اولیه"),
    )
    pending_mismatch_penalty = models.PositiveIntegerField(
        _("جریمه معلق عدم تطابق فالوور (تومان)"),
        default=0,
        help_text=_("در صورت اتصال پیج بالای ۳۰ هزار فالوور بدون ظرفیت حرفه‌ای، ۲۰٬۰۰۰ تومان ثبت و در ارتقای بعدی دریافت می‌شود."),
    )
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)

    class Meta:
        db_table = "windirect_subscriptionaccount"
        verbose_name = _("حساب اشتراک")
        verbose_name_plural = _("حساب های اشتراک")
        ordering = ["-pk"]

    def __str__(self):
        return str(self.user)


class SubscriptionOrder(models.Model):
    """قیمت قطعی و عملیات درخواستی؛ مستقل از ویرایش بعدی پلن."""

    class Kind(models.TextChoices):
        PURCHASE = "purchase", _("خرید یا تمدید")
        UPGRADE = "upgrade", _("ارتقا / افزودن پیج")
        UPGRADE_RENEW = "upgrade_renew", _("ارتقا و تمدید")

    class Status(models.TextChoices):
        PENDING = "pending", _("در انتظار پرداخت")
        PAID = "paid", _("پرداخت و فعال‌سازی موفق")
        CANCELLED = "cancelled", _("لغوشده")
        CREDITED = "credited", _("وجه تأییدشده به کیف پول برگشت")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="windirect_orders",
        verbose_name=_("خریدار"),
    )
    offer = models.ForeignKey(
        SubscriptionOffer, on_delete=models.PROTECT, verbose_name=_("دورهٔ انتخاب‌شده")
    )
    kind = models.CharField(
        _("نوع سفارش"), max_length=15, choices=Kind.choices, default=Kind.PURCHASE
    )
    status = models.CharField(
        _("وضعیت"), max_length=15, choices=Status.choices, default=Status.PENDING
    )
    quote = models.JSONField(_("نسخهٔ قیمت و شرایط خرید"), default=dict)
    account_revision = models.PositiveIntegerField(
        _("نسخهٔ حساب هنگام سفارش"), default=0
    )
    referral = models.ForeignKey(
        ReferralCode,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name=_("کد معرفی"),
    )
    created_at = jmodels.jDateTimeField(_("تاریخ ثبت"), auto_now_add=True)
    updated_at = jmodels.jDateTimeField(_("تاریخ آخرین ویرایش"), auto_now=True)
    settled_at = jmodels.jDateTimeField(_("تاریخ تعیین تکلیف"), null=True, blank=True)

    class Meta:
        db_table = "windirect_subscriptionorder"
        verbose_name = _("سفارش اشتراک")
        verbose_name_plural = _("سفارش ‌های اشتراک")
        ordering = ["-pk"]
        indexes = [
            models.Index(fields=["user", "status"], name="wd_order_owner_status")
        ]

    def __str__(self):
        return f"اشتراک #{self.pk} — {self.user}"


class UserSubscription(models.Model):
    """یک بازهٔ دسترسی رایگان، پولی یا هدیه با ظرفیت دقیق پیج‌های اقتصادی و حرفه‌ای."""

    class Kind(models.TextChoices):
        TRIAL = "trial", _("رایگان")
        PAID = "paid", _("خریداری‌شده")
        GIFT = "gift", _("هدیه")

    account = models.ForeignKey(
        SubscriptionAccount,
        on_delete=models.PROTECT,
        related_name="periods",
        verbose_name=_("حساب اشتراک"),
    )
    offer = models.ForeignKey(
        SubscriptionOffer, on_delete=models.PROTECT, verbose_name=_("دورهٔ مبنا")
    )
    order = models.ForeignKey(
        SubscriptionOrder,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="periods",
        verbose_name=_("سفارش ایجادکننده"),
    )
    kind = models.CharField(_("نوع دسترسی"), max_length=10, choices=Kind.choices)
    starts_at = jmodels.jDateTimeField(_("شروع دسترسی"))
    ends_at = jmodels.jDateTimeField(_("پایان دسترسی"))
    capabilities = models.JSONField(_("امکانات و ظرفیت پیج‌ها"), default=dict)
    plan_name = models.CharField(_("نام پلن هنگام خرید"), max_length=100)
    duration_days = models.PositiveSmallIntegerField(_("مدت دورهٔ فروش مبنا"))
    is_superseded = models.BooleanField(_("بازهٔ جایگزین‌شده در ارتقا"), default=False)
    credit_daily = models.DecimalField(
        _("اعتبار روزانهٔ بدون مالیات؛ تومان"),
        max_digits=22,
        decimal_places=8,
        default=0,
    )
    created_at = jmodels.jDateTimeField(_("تاریخ ثبت"), auto_now_add=True)

    class Meta:
        db_table = "windirect_usersubscription"
        verbose_name = _("بازهٔ اشتراک کاربر")
        verbose_name_plural = _("بازه های اشتراک کاربران")
        ordering = ["starts_at", "pk"]
        indexes = [
            models.Index(fields=["account", "ends_at"], name="wd_period_account_end")
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")),
                name="wd_period_positive",
            )
        ]

    def __str__(self):
        return f"{self.account} — {self.plan_name}"


class ReferralRedemption(models.Model):
    """ثبت استفاده از یک کد معرف (هر خریدار از هر کد معرف فقط یک‌بار می‌تواند استفاده کند)."""

    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="windirect_referral_redemptions",
        verbose_name=_("خریدار"),
    )
    referral = models.ForeignKey(
        ReferralCode,
        on_delete=models.PROTECT,
        related_name="redemptions",
        verbose_name=_("کد معرف"),
    )
    order = models.OneToOneField(
        SubscriptionOrder, on_delete=models.PROTECT, verbose_name=_("سفارش موفق")
    )
    buyer_days = models.PositiveSmallIntegerField(_("روز هدیهٔ خریدار"), default=3)
    owner_days = models.PositiveSmallIntegerField(_("روز هدیهٔ معرف"), default=0)
    created_at = jmodels.jDateTimeField(_("تاریخ ثبت"), auto_now_add=True)

    class Meta:
        db_table = "windirect_referralredemption"
        verbose_name = _("استفادهٔ موفق از کد معرف")
        verbose_name_plural = _("استفاده های موفق از کد معرف")
        ordering = ["-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["buyer", "referral"], name="wd_buyer_referral_once"
            )
        ]

    def __str__(self):
        return f"{self.buyer} — {self.referral}"


class SubscriptionGift(models.Model):
    """دفتر روزهای هدیه؛ ثبت می‌کند هدیه ذخیره یا به کدام دوره افزوده شده است."""

    account = models.ForeignKey(
        SubscriptionAccount,
        on_delete=models.PROTECT,
        related_name="gifts",
        verbose_name=_("حساب"),
    )
    redemption = models.ForeignKey(
        ReferralRedemption, on_delete=models.PROTECT, verbose_name=_("معرفی موفق")
    )
    days = models.PositiveSmallIntegerField(_("تعداد روز"))
    period = models.ForeignKey(
        UserSubscription,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name=_("بازهٔ تخصیص‌یافته"),
    )
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)

    class Meta:
        db_table = "windirect_subscriptiongift"
        verbose_name = _("هدیهٔ اشتراک")
        verbose_name_plural = _("هدایا اشتراک")
        ordering = ["-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["account", "redemption"], name="wd_unique_referral_gift"
            )
        ]

    def __str__(self):
        return f"{self.account} — {self.days} روز"


class AffiliateCommission(models.Model):
    """دفتر کامل تسهیم درآمد ۵ حالته و تمدید مادام‌العمر وین دایرکت (مبنای داشبورد بازاریابی)."""

    class Scenario(models.TextChoices):
        ORGANIC = "organic", _("خرید مستقیم (بدون کد معرف)")
        CUSTOMER_ORGANIC = "customer_organic", _("کد معرف مشتری مستقیم")
        PARTNER_DIRECT = "partner_direct", _("کد معرف شریک تجاری")
        MARKETER_SUB = "marketer_sub", _("کد معرف بازاریاب زیرمجموعه")
        CUSTOMER_FROM_NETWORK = "customer_from_network", _("کد معرف مشتری جذب‌شده (نسل ۱)")
        LIFETIME_RENEWAL = "lifetime_renewal", _("تمدید مادام‌العمر مشتری جذب‌شده")

    order = models.OneToOneField(
        SubscriptionOrder,
        on_delete=models.PROTECT,
        related_name="affiliate_commission",
        verbose_name=_("سفارش اشتراک"),
    )
    invoice_id = models.PositiveBigIntegerField(_("شناسه فاکتور"), null=True, blank=True)
    scenario = models.CharField(
        _("سناریوی تسهیم"),
        max_length=30,
        choices=Scenario.choices,
        default=Scenario.ORGANIC,
    )
    net_amount = models.PositiveBigIntegerField(_("مبلغ خالص بدون مالیات (تومان)"), default=0)
    api_cost = models.PositiveBigIntegerField(_("هزینه برآوردی API (تومان)"), default=0)
    server_maintenance = models.PositiveBigIntegerField(_("نگهداری سرور ۵٪ (تومان)"), default=0)
    net_profit = models.PositiveBigIntegerField(_("سود خالص قابل تقسیم (تومان)"), default=0)

    ceo_amount = models.PositiveBigIntegerField(_("سهم مدیرعامل"), default=0)
    developer_amount = models.PositiveBigIntegerField(_("سهم توسعه‌دهنده"), default=0)
    partner_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="windirect_partner_commissions",
        verbose_name=_("شریک تجاری"),
    )
    partner_amount = models.PositiveBigIntegerField(_("سهم شریک تجاری"), default=0)
    marketer_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="windirect_marketer_commissions",
        verbose_name=_("بازاریاب زیرمجموعه"),
    )
    marketer_amount = models.PositiveBigIntegerField(_("سهم بازاریاب زیرمجموعه"), default=0)
    paid_out = models.BooleanField(_("واریز به کیف پول انجام شده"), default=False)
    created_at = jmodels.jDateTimeField(_("تاریخ ثبت"), auto_now_add=True)

    class Meta:
        db_table = "windirect_affiliatecommission"
        verbose_name = _("تسهیم درآمد وین دایرکت")
        verbose_name_plural = _("تسهیم‌های درآمد وین دایرکت")
        ordering = ["-pk"]
        indexes = [
            models.Index(fields=["partner_user", "created_at"], name="wd_aff_partner_dt"),
            models.Index(fields=["marketer_user", "created_at"], name="wd_aff_marketer_dt"),
        ]

    def __str__(self):
        return f"تسهیم سفارش #{self.order_id} ({self.get_scenario_display()})"


class WindirectCoupon(models.Model):
    """مدل کد تخفیف قدیمی (حفظ‌شده صرفاً برای سازگاری مایگریشن‌های قبلی؛ در جریان خرید جدید غیرفعال است)."""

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
        db_table = "windirect_windirectcoupon"
        verbose_name = _("کد تخفیف (آرشیو)")
        verbose_name_plural = _("کد های تخفیف (آرشیو)")
        ordering = ["-created_at"]

    def __str__(self):
        return self.code

    def is_valid(self, now=None):
        from product.direct.subscriptions.services import _as_datetime

        now = now or timezone.now()
        if not self.is_active:
            return False
        if self.expires_at and _as_datetime(self.expires_at) <= now:
            return False
        if self.max_uses and self.used_count >= self.max_uses:
            return False
        return True

    def calculate_discount(self, base_amount):
        base_amount = int(base_amount)
        if self.discount_type == self.DiscountType.PERCENTAGE:
            discount = int(base_amount * float(self.value) / 100)
        else:
            discount = int(self.value)
        return min(discount, base_amount)
