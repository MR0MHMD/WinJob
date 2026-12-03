"""مدل‌های ابزارهای تعاملی وین دایرکت: ویترین‌ساز (Showcase) و فرم‌ساز مکالمه‌ای (ConversationForm)."""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, URLValidator
from django.db import models
from django.utils.translation import gettext_lazy as _
from django_jalali.db import models as jmodels

from product.direct.common.models import PanelAsset


# =============================================================================
# ویترین‌ساز (کارت‌های اسلایدی)
# =============================================================================


class Showcase(PanelAsset):
    """مجموعهٔ مرتب تا ۱۰ کارت اسلایدی برای ارسال در پاسخ هوشمند (پست، استوری و دایرکت)."""

    class Meta(PanelAsset.Meta):
        db_table = "windirect_showcase"
        verbose_name = _("ویترین")
        verbose_name_plural = _("ویترین‌ها")

    def to_boxapi_elements(self) -> list[dict]:
        """کارت‌های ویترین را به فرمت رسمی Generic Template تبدیل می‌کند (حداکثر ۱۰ کارت)."""
        elements = []
        for card in self.cards.select_related("media_upload").order_by("position", "pk")[:10]:
            el = card.to_boxapi_element()
            if el:
                elements.append(el)
        return elements


class ShowcaseCard(models.Model):
    """هر کارت تصویری ویترین با تصویر ابری و تا ۳ دکمه (لینک‌دار یا تعاملی)."""

    showcase = models.ForeignKey(
        Showcase,
        on_delete=models.CASCADE,
        related_name="cards",
        verbose_name=_("ویترین"),
    )
    title = models.CharField(_("عنوان کارت"), max_length=80)
    subtitle = models.CharField(_("توضیحات"), max_length=80, blank=True, default="")
    media_upload = models.ForeignKey(
        "automations.MediaUpload",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="showcase_cards",
        verbose_name=_("تصویر آپلودشده"),
    )
    image_url = models.URLField(
        _("پیوند تصویر"),
        max_length=1000,
        blank=True,
        default="",
        validators=[URLValidator(schemes=["https", "http"])],
        help_text=_("نشانی عمومی تصویر محصول (اختیاری در صورت آپلود ابری)"),
    )
    buttons = models.JSONField(
        _("دکمه‌های کارت"),
        default=list,
        blank=True,
        help_text=_("حداکثر ۳ دکمه با عنوان و لینک یا حالت تعاملی."),
    )
    button_title = models.CharField(_("عنوان دکمه (سازگاری)"), max_length=20, blank=True, default="")
    button_url = models.URLField(
        _("پیوند دکمه (سازگاری)"),
        max_length=1000,
        blank=True,
        default="",
        validators=[URLValidator(schemes=["https", "http"])],
    )
    position = models.PositiveSmallIntegerField(
        _("ترتیب نمایش"),
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )

    class Meta:
        db_table = "windirect_showcasecard"
        verbose_name = _("کارت ویترین")
        verbose_name_plural = _("کارت‌های ویترین")
        ordering = ["position", "pk"]

    def __str__(self):
        return self.title

    def get_image_url(self) -> str:
        if self.media_upload_id and self.media_upload:
            return self.media_upload.boxapi_url or ""
        return (self.image_url or "").strip()

    def get_normalized_buttons(self) -> list[dict]:
        """لیست دکمه‌های کارت (با سازگاری عقب‌رو با button_title/button_url قدیمی)."""
        if isinstance(self.buttons, list) and self.buttons:
            return self.buttons[:3]
        if self.button_title:
            return [
                {
                    "title": self.button_title,
                    "has_url": bool(self.button_url),
                    "url": self.button_url or "",
                }
            ]
        return []

    def to_boxapi_element(self) -> dict | None:
        from product.direct.automations.services import build_boxapi_buttons

        title = (self.title or "").strip()[:80]
        if not title:
            return None
        element: dict = {"title": title}
        subtitle = (self.subtitle or "").strip()[:80]
        if subtitle:
            element["subtitle"] = subtitle
        img = self.get_image_url()
        if img:
            element["image_url"] = img
        btns = build_boxapi_buttons(self.get_normalized_buttons())
        if btns:
            element["buttons"] = btns
        return element


# =============================================================================
# فرم‌ساز مکالمه‌ای
# =============================================================================


class ConversationForm(PanelAsset):
    """تعریف پرسش‌نامه‌ای که پاسخ‌ها را مرحله‌به‌مرحله در دایرکت دریافت می‌کند."""

    class DuplicatePolicy(models.TextChoices):
        NEW_RECORD = "new_record", _("ثبت رکورد جدید")
        OVERWRITE = "overwrite", _("ویرایش و جایگزینی رکورد قبلی")
        BLOCK = "block", _("جلوگیری از ثبت مجدد")

    TIMEOUT_CHOICES = [
        (15, _("۱۵ دقیقه")),
        (30, _("۳۰ دقیقه")),
        (60, _("۱ ساعت")),
        (360, _("۶ ساعت")),
        (1440, _("۲۴ ساعت")),
    ]

    completion_text = models.TextField(
        _("پیام پایان فرم"),
        max_length=1000,
        default="پاسخ‌های شما با موفقیت ثبت شد. همکاران ما با شما تماس می‌گیرند.",
    )
    cancel_keyword = models.CharField(_("کلمهٔ لغو فرم"), max_length=50, default="لغو")
    save_incomplete = models.BooleanField(
        _("ذخیره پاسخ‌نامه‌های ناقص"),
        default=False,
        help_text=_("اگر غیرفعال باشد، پاسخ‌های میانی در کش موقت نگه داشته می‌شوند و فقط پس از تکمیل فرم در دیتابیس ثبت می‌گردند."),
    )
    duplicate_policy = models.CharField(
        _("رفتار هنگام تکمیل مجدد توسط همان کاربر"),
        max_length=20,
        choices=DuplicatePolicy.choices,
        default=DuplicatePolicy.NEW_RECORD,
    )
    already_submitted_text = models.CharField(
        _("پیام تکرار غیرمجاز"),
        max_length=500,
        blank=True,
        default="شما قبلاً این فرم را تکمیل کرده‌اید.",
    )
    session_timeout_minutes = models.PositiveSmallIntegerField(
        _("مهلت تکمیل فرم (دقیقه)"),
        default=60,
        choices=TIMEOUT_CHOICES,
    )

    class Meta(PanelAsset.Meta):
        db_table = "windirect_conversationform"
        verbose_name = _("فرم مکالمه‌ای")
        verbose_name_plural = _("فرم‌های مکالمه‌ای")


class FormQuestion(models.Model):
    """پرسش و نوع اعتبارسنجی پاسخ در یک فرم."""

    class Kind(models.TextChoices):
        TEXT = "text", _("متن")
        NUMBER = "number", _("عدد صحیح")
        EMAIL = "email", _("ایمیل")
        PHONE = "phone", _("شماره همراه ایران")
        CHOICE = "choice", _("انتخاب از گزینه‌ها")

    form = models.ForeignKey(
        ConversationForm,
        on_delete=models.CASCADE,
        related_name="questions",
        verbose_name=_("فرم"),
    )
    prompt = models.CharField(_("متن سؤال"), max_length=500)
    kind = models.CharField(
        _("نوع پاسخ"), max_length=15, choices=Kind.choices, default=Kind.TEXT
    )
    options = models.TextField(
        _("گزینه‌ها"),
        blank=True,
        max_length=1000,
        help_text=_("فقط برای سؤال انتخابی؛ هر گزینه در یک خط (۲ تا ۱۰ گزینه)."),
    )
    position = models.PositiveSmallIntegerField(
        _("ترتیب"),
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )

    class Meta:
        db_table = "windirect_formquestion"
        verbose_name = _("سؤال فرم")
        verbose_name_plural = _("سؤال‌های فرم")
        ordering = ["position", "pk"]

    def __str__(self):
        return self.prompt

    def option_list(self) -> list[str]:
        return [o.strip() for o in self.options.splitlines() if o.strip()]

    def clean(self):
        if self.kind == self.Kind.CHOICE:
            if not 2 <= len(self.option_list()) <= 10:
                raise ValidationError({"options": _("سؤال انتخابی باید ۲ تا ۱۰ گزینه داشته باشد.")})
        else:
            self.options = ""


class FormSubmission(models.Model):
    """پاسخ‌نامهٔ یک کاربر برای یک فرم (با اسنپ‌شات سؤال‌ها برای پایداری گزارش)."""

    class Status(models.TextChoices):
        ACTIVE = "active", _("در حال تکمیل")
        COMPLETED = "completed", _("تکمیل‌شده")
        CANCELLED = "cancelled", _("لغوشده")

    form = models.ForeignKey(
        ConversationForm,
        on_delete=models.CASCADE,
        related_name="submissions",
        verbose_name=_("فرم"),
    )
    connection = models.ForeignKey(
        "connections.InstagramConnection",
        on_delete=models.CASCADE,
        related_name="form_submissions",
        verbose_name=_("حساب اینستاگرام"),
    )
    sender_id = models.CharField(_("شناسه فرستنده"), max_length=100)
    sender_username = models.CharField(_("نام کاربری"), max_length=100, blank=True)
    status = models.CharField(
        _("وضعیت"), max_length=15, choices=Status.choices, default=Status.ACTIVE
    )
    schema = models.JSONField(_("ساختار سؤال‌ها در زمان شروع"), default=dict)
    answers = models.JSONField(_("پاسخ‌ها"), default=list)
    created_at = jmodels.jDateTimeField(_("تاریخ شروع"), auto_now_add=True)
    completed_at = jmodels.jDateTimeField(_("تاریخ تکمیل"), null=True, blank=True)

    class Meta:
        db_table = "windirect_formsubmission"
        verbose_name = _("پاسخ‌نامه")
        verbose_name_plural = _("پاسخ‌نامه‌ها")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["connection", "sender_id", "status"]),
            models.Index(fields=["form", "status"]),
        ]

    def __str__(self):
        return f"{self.form} — {self.sender_username or self.sender_id}"
