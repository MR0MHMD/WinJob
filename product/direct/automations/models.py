"""مدل‌های یکپارچهٔ پاسخ هوشمند (کامنت پست، کامنت لایو و پیام دایرکت با تا ۵ پیام مرتب‌شده)."""

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django_jalali.db import models as jmodels


class Automation(models.Model):
    """پاسخ هوشمند: پیکربندی کامل یک قاعده پاسخ‌دهی به کامنت (پست/لایو) یا دایرکت."""

    class TargetType(models.TextChoices):
        POST = "post", _("پست و ریلز")
        STORY = "story", _("ریپلای استوری")
        DIRECT = "direct", _("پیام دایرکت")

    class ReplyChannel(models.TextChoices):
        COMMENT = "comment", _("پاسخ در کامنت")
        DIRECT = "direct", _("پاسخ در دایرکت")
        BOTH = "both", _("کامنت و دایرکت هم‌زمان")

    class MatchType(models.TextChoices):
        CONTAINS = "contains", _("شامل")
        EXACT = "exact", _("برابر")
        ANY = "any", _("هر متنی (بدون نیاز به کلیدواژه)")

    class DirectKind(models.TextChoices):
        TEXT = "text", _("متن")
        IMAGE = "image", _("تصویر")
        VIDEO = "video", _("ویدیو")
        AUDIO = "audio", _("صوت")
        FILE = "file", _("فایل (PDF)")
        SHOWCASE = "showcase", _("ویترین (کارت اسلایدی)")
        FORM = "form", _("فرم هوشمند")

    class FollowMode(models.TextChoices):
        NONE = "none", _("بدون پیام فالو (ارسال مستقیم)")
        INVITE = "invite", _("دعوت به فالو (پیشنهادی و ایمن)")
        REQUIRED = "required", _("فالو اجباری (ریسک بالا)")

    # ==================== مالکیت و نام ====================
    connection = models.ForeignKey(
        "connections.InstagramConnection",
        on_delete=models.CASCADE,
        related_name="automations",
        verbose_name=_("حساب اینستاگرام"),
    )
    name = models.CharField(_("نام پاسخ هوشمند"), max_length=150)

    # ==================== نوع هدف (پست / لایو / دایرکت) ====================
    target_type = models.CharField(
        _("نوع محرک"),
        max_length=10,
        choices=TargetType.choices,
        default=TargetType.POST,
    )

    # ==================== انتخاب پست (فقط post) ====================
    post_media_id = models.CharField(
        _("شناسه پست انتخاب‌شده"),
        max_length=100,
        blank=True,
        help_text=_("اگر خالی باشد، قانون روی همهٔ پست‌ها اعمال می‌شود."),
    )
    post_is_simulated = models.BooleanField(
        _("پست آزمایشی"),
        default=False,
        help_text=_("فیلد قدیمی جهت سازگاری؛ در نسخهٔ رسمی همیشه False است."),
    )

    # ==================== تطبیق ====================
    match_type = models.CharField(
        _("نوع تطبیق"),
        max_length=10,
        choices=MatchType.choices,
        default=MatchType.CONTAINS,
    )

    # ==================== کانال پاسخ ====================
    reply_channel = models.CharField(
        _("کانال پاسخ"),
        max_length=10,
        choices=ReplyChannel.choices,
        default=ReplyChannel.DIRECT,
    )

    # ==================== پیام آغازگر دریافت محتوا (کامنت چندپیامه) ====================
    opening_prompt_text = models.TextField(
        _("متن پیام دریافت محتوا"),
        max_length=500,
        blank=True,
        default="",
        help_text=_("برای پاسخ کامنت با بیش از یک پیام ارسال می‌شود تا چت رسمی باز شود."),
    )
    opening_prompt_button = models.CharField(
        _("متن دکمه دریافت محتوا"),
        max_length=50,
        blank=True,
        default="",
        help_text=_("مثلاً: دریافت محتوا"),
    )

    # ==================== حالت فالو (بدون فالو / دعوت نرم / فالو اجباری) ====================
    follow_mode = models.CharField(
        _("حالت فالو"),
        max_length=12,
        choices=FollowMode.choices,
        default=FollowMode.NONE,
    )
    follow_invite_text = models.TextField(
        _("متن دعوت دوستانه به فالو"),
        max_length=300,
        blank=True,
        default="",
        help_text=_("در حالت «دعوت به فالو»، بدون شرط و قفل به انتهای پیام دایرکت اضافه می‌شود."),
    )
    require_follow = models.BooleanField(_("فالو اجباری"), default=False)
    follow_prompt_text = models.TextField(
        _("متن پیام فالو"),
        max_length=500,
        blank=True,
        help_text=_("مثلاً: لطفاً اول پیجمون رو فالو کن 🙃"),
    )
    follow_prompt_button = models.CharField(
        _("متن دکمه فالو"),
        max_length=50,
        blank=True,
        help_text=_("مثلاً: فالو کردم"),
    )
    append_auto_label = models.BooleanField(
        _("درج برچسب «(پیام خودکار 🤖)»"),
        default=False,
        help_text=_("درج عبارت کوتاه «(پیام خودکار 🤖)» در انتهای پیام دایرکت برای شفاف‌سازی طبق قوانین متا."),
    )

    # ==================== فیلدهای سازگاری با پیام اول (Legacy / Summary) ====================
    direct_message_kind = models.CharField(
        _("نوع محتوای دایرکت"),
        max_length=10,
        choices=DirectKind.choices,
        default=DirectKind.TEXT,
        blank=True,
    )
    direct_message_text = models.TextField(
        _("متن دایرکت"),
        max_length=2000,
        blank=True,
    )
    media_upload = models.OneToOneField(
        "MediaUpload",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="automation",
        verbose_name=_("فایل مدیا"),
        help_text=_("فایل آپلود شده در BoxAPI"),
    )

    # ==================== وضعیت و زمان ====================
    is_active = models.BooleanField(_("فعال"), default=True)
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)
    updated_at = jmodels.jDateTimeField(_("تاریخ ویرایش"), auto_now=True)

    class Meta:
        db_table = "windirect_automation"
        verbose_name = _("پاسخ هوشمند")
        verbose_name_plural = _("پاسخ‌های هوشمند")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["connection", "is_active", "target_type"]),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        """اعتبارسنجی‌های سطح مدل با پشتیبانی از محرک دایرکت و پاسخ‌های چندگانه."""
        super().clean()

        # همگام‌سازی خودکار follow_mode و require_follow برای سازگاری کامل با کدهای قبلی
        if self.follow_mode == self.FollowMode.REQUIRED:
            self.require_follow = True
        elif self.follow_mode in (self.FollowMode.NONE, self.FollowMode.INVITE):
            if self.require_follow and self.follow_mode == self.FollowMode.NONE:
                self.follow_mode = self.FollowMode.REQUIRED
            else:
                self.require_follow = False

        if self.target_type in (self.TargetType.DIRECT, self.TargetType.STORY):
            self.reply_channel = self.ReplyChannel.DIRECT
            self.require_follow = False
            if self.follow_mode == self.FollowMode.REQUIRED:
                self.follow_mode = self.FollowMode.NONE
            self.opening_prompt_text = ""
            self.opening_prompt_button = ""
            if self.target_type == self.TargetType.DIRECT:
                self.post_media_id = ""
                if self.match_type == self.MatchType.ANY:
                    raise ValidationError(
                        {"match_type": "حالت پاسخ به هر متنی فقط برای کامنت پست و ریپلای استوری مجاز است."}
                    )

        if self.reply_channel == self.ReplyChannel.COMMENT:
            self.require_follow = False
            self.follow_mode = self.FollowMode.NONE

        if self.require_follow:
            if self.target_type in (self.TargetType.DIRECT, self.TargetType.STORY):
                raise ValidationError(
                    {"require_follow": "فالو اجباری فقط برای کامنت مجاز است و در دایرکت یا استوری کاربرد ندارد."}
                )
            if self.reply_channel not in (self.ReplyChannel.DIRECT, self.ReplyChannel.BOTH):
                raise ValidationError(
                    {"require_follow": "فالو اجباری فقط برای پاسخ در دایرکت مجاز است."}
                )
            if not self.follow_prompt_text.strip():
                raise ValidationError(
                    {"follow_prompt_text": "متن پیام فالو را وارد کنید."}
                )
            if not self.follow_prompt_button.strip():
                raise ValidationError(
                    {"follow_prompt_button": "متن دکمه فالو را وارد کنید."}
                )


    def get_ordered_response_items(self):
        """
        لیست مرتب‌شدهٔ پیام‌های دایرکت (تا ۵ پیام) را برمی‌گرداند.
        اگر قانون قدیمی بوده و هنوز response_items نداشته باشد، به‌صورت خودکار یک آیتم سازگار برمی‌گرداند.
        """
        items = list(self.response_items.select_related("media_upload", "showcase", "conversation_form").order_by("position", "pk"))
        if items:
            return items

        if self.direct_message_kind == self.DirectKind.TEXT and self.direct_message_text.strip():
            return [
                AutomationResponseItem(
                    automation=self,
                    position=1,
                    kind=self.DirectKind.TEXT,
                    text=self.direct_message_text.strip(),
                    buttons=[],
                )
            ]
        if self.media_upload_id and self.media_upload:
            return [
                AutomationResponseItem(
                    automation=self,
                    position=1,
                    kind=self.direct_message_kind or self.media_upload.file_kind,
                    media_upload=self.media_upload,
                )
            ]
        return []

    def has_media_file(self):
        """چک می‌کند آیا قانون حداقل یک فایل مدیا دارد."""
        return bool(self.media_upload_id) or self.response_items.filter(media_upload__isnull=False).exists()

    def get_media_url(self):
        if self.media_upload:
            return self.media_upload.boxapi_url
        return ""

    def get_media_size_display(self):
        if self.media_upload:
            return self.media_upload.get_size_display()
        return ""


class AutomationResponseItem(models.Model):
    """هر پیام مرتب‌شده در توالی پاسخ دایرکت یک پاسخ هوشمند (حداکثر ۵ پیام)."""

    automation = models.ForeignKey(
        Automation,
        on_delete=models.CASCADE,
        related_name="response_items",
        verbose_name=_("پاسخ هوشمند"),
    )
    position = models.PositiveSmallIntegerField(_("ترتیب ارسال"), default=1)
    kind = models.CharField(
        _("نوع پیام"),
        max_length=10,
        choices=Automation.DirectKind.choices,
        default=Automation.DirectKind.TEXT,
    )
    text = models.TextField(_("متن پیام"), max_length=2000, blank=True, default="")
    buttons = models.JSONField(
        _("دکمه‌های پیام متنی"),
        default=list,
        blank=True,
        help_text=_("لیست دکمه‌ها: عنوان، لینک‌دار یا تعاملی (حداکثر ۳ دکمه)."),
    )
    media_upload = models.ForeignKey(
        "MediaUpload",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="response_items",
        verbose_name=_("فایل مدیا در BoxAPI"),
    )
    showcase = models.ForeignKey(
        "tools.Showcase",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="response_items",
        verbose_name=_("ویترین اسلایدی"),
    )
    conversation_form = models.ForeignKey(
        "tools.ConversationForm",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="response_items",
        verbose_name=_("فرم هوشمند"),
    )
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)

    class Meta:
        db_table = "windirect_automationresponseitem"
        verbose_name = _("آیتم پاسخ هوشمند")
        verbose_name_plural = _("آیتم‌های پاسخ هوشمند")
        ordering = ["position", "pk"]

    def __str__(self):
        return f"#{self.position} ({self.get_kind_display()}) — {self.automation.name}"


class AutomationKeyword(models.Model):
    """فعال‌سازهای یک پاسخ هوشمند (حداکثر ۳ کلمه)."""

    automation = models.ForeignKey(
        Automation,
        on_delete=models.CASCADE,
        related_name="keywords",
        verbose_name=_("پاسخ هوشمند"),
    )
    value = models.CharField(_("فعال‌ساز"), max_length=100)
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)

    class Meta:
        db_table = "windirect_automationkeyword"
        verbose_name = _("فعال‌ساز")
        verbose_name_plural = _("فعال‌سازها")
        ordering = ["pk"]

    def __str__(self):
        return self.value


class CommentReplyTemplate(models.Model):
    """متن‌های پاسخ کامنت برای یک قانون (حداکثر ۳ متن، انتخاب تصادفی ضداسپم)."""

    automation = models.ForeignKey(
        Automation,
        on_delete=models.CASCADE,
        related_name="comment_replies",
        verbose_name=_("پاسخ هوشمند"),
    )
    text = models.TextField(_("متن پاسخ کامنت"), max_length=1000)
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True)

    class Meta:
        db_table = "windirect_commentreplytemplate"
        verbose_name = _("متن پاسخ کامنت")
        verbose_name_plural = _("متن‌های پاسخ کامنت")
        ordering = ["pk"]

    def __str__(self):
        return self.text[:50]


class IncomingComment(models.Model):
    """ثبت هر کامنت دریافت‌شده برای جلوگیری از اجرای تکراری و نگهداری سابقه."""

    connection = models.ForeignKey(
        "connections.InstagramConnection",
        on_delete=models.PROTECT,
        related_name="comment_events",
        verbose_name=_("حساب اینستاگرام"),
    )
    external_comment_id = models.CharField(_("شناسه کامنت"), max_length=100)
    media_id = models.CharField(_("شناسه پست/لایو"), max_length=100)
    text = models.TextField(_("متن کامنت"), max_length=2000)
    customer_id = models.CharField(
        _("شناسه کاربر کامنت‌کننده"),
        max_length=100,
        blank=True,
        default="",
    )
    customer_username = models.CharField(
        _("نام کاربری کامنت‌کننده"),
        max_length=100,
        blank=True,
        default="",
    )
    created_at = jmodels.jDateTimeField(_("تاریخ دریافت"), auto_now_add=True)

    class Meta:
        db_table = "windirect_commentevent"
        verbose_name = _("رویداد کامنت")
        verbose_name_plural = _("رویدادهای کامنت")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "external_comment_id"],
                name="wd_unique_comment_per_connection",
            )
        ]

    def __str__(self):
        return f"{self.external_comment_id} (@{self.connection.username})"


class AutomationExecution(models.Model):
    """نتیجهٔ اجرای هر قانون روی یک رویداد کامنت."""

    class Status(models.TextChoices):
        SIMULATED = "simulated", _("شبیه‌سازی شده")
        SENT = "sent", _("ارسال شده")
        FAILED = "failed", _("ناموفق")
        FOLLOW_REQUIRED = "follow_required", _("در انتظار اقدام کاربر")

    automation = models.ForeignKey(
        Automation,
        on_delete=models.CASCADE,
        related_name="executions",
        verbose_name=_("پاسخ هوشمند"),
    )
    event = models.ForeignKey(
        IncomingComment,
        on_delete=models.CASCADE,
        related_name="executions",
        verbose_name=_("رویداد کامنت"),
    )
    status = models.CharField(
        _("وضعیت اجرا"),
        max_length=20,
        choices=Status.choices,
        default=Status.SIMULATED,
    )
    response_payload = models.JSONField(_("جزئیات پاسخ"), default=dict)
    created_at = jmodels.jDateTimeField(_("تاریخ اجرا"), auto_now_add=True)

    class Meta:
        db_table = "windirect_automationexecution"
        verbose_name = _("اجرای پاسخ هوشمند")
        verbose_name_plural = _("اجراهای پاسخ هوشمند")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["automation", "event"],
                name="wd_unique_execution_per_rule_event",
            )
        ]

    def __str__(self):
        return f"{self.automation.name} → {self.get_status_display()}"


class MediaUpload(models.Model):
    """فایل‌های آپلود شده در فضای ابری BoxAPI (بدون ذخیره روی سرور محلی)."""

    class Status(models.TextChoices):
        PENDING = "pending", _("در انتظار")
        ATTACHED = "attached", _("متصل")
        ORPHAN = "orphan", _("یتیم — منقضی شده")

    boxapi_file_id = models.CharField(
        _("شناسه فایل در BoxAPI"),
        max_length=100,
        unique=True,
        help_text=_("UUID فایل در BoxAPI برای حذف"),
    )
    boxapi_url = models.URLField(_("URL فایل در BoxAPI"), max_length=500)
    file_name = models.CharField(_("نام اصلی فایل"), max_length=255)
    file_size = models.PositiveIntegerField(_("حجم فایل (بایت)"))
    file_kind = models.CharField(
        _("نوع فایل"),
        max_length=10,
        help_text=_("image / video / audio / file"),
    )
    status = models.CharField(
        _("وضعیت"),
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    created_at = jmodels.jDateTimeField(_("تاریخ ایجاد"), auto_now_add=True, db_index=True)
    attached_at = jmodels.jDateTimeField(_("تاریخ اتصال"), null=True, blank=True)

    class Meta:
        db_table = "windirect_mediaupload"
        verbose_name = _("فایل آپلود شده")
        verbose_name_plural = _("فایل های آپلود شده")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
        ]

    def __str__(self):
        return f"{self.file_name} ({self.get_status_display()})"

    def get_size_display(self):
        size = self.file_size
        if not size:
            return ""
        if size < 1024:
            return f"{size} بایت"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} کیلوبایت"
        return f"{size / (1024 * 1024):.2f} مگابایت"

    def mark_attached(self):
        self.status = self.Status.ATTACHED
        self.attached_at = timezone.now()
        self.save(update_fields=["status", "attached_at"])

    def mark_orphan(self):
        self.status = self.Status.ORPHAN
        self.save(update_fields=["status"])


class IncomingDirectMessage(models.Model):
    """ثبت هر پیام دایرکت یا ریپلای استوری دریافت‌شده برای جلوگیری از اجرای تکراری و گزارش‌گیری."""

    connection = models.ForeignKey(
        "connections.InstagramConnection",
        on_delete=models.CASCADE,
        related_name="direct_events",
        verbose_name=_("حساب اینستاگرام"),
    )
    external_message_id = models.CharField(_("شناسه پیام"), max_length=150)
    sender_id = models.CharField(_("شناسه فرستنده"), max_length=100, blank=True, default="")
    text = models.TextField(_("متن پیام"), max_length=2000, blank=True, default="")
    response = models.JSONField(_("جزئیات پاسخ"), default=dict, blank=True)
    created_at = jmodels.jDateTimeField(_("تاریخ دریافت"), auto_now_add=True, db_index=True)

    class Meta:
        db_table = "windirect_smartdirectevent"
        verbose_name = _("رویداد دایرکت و استوری")
        verbose_name_plural = _("رویدادهای دایرکت و استوری")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "external_message_id"],
                name="wd_unique_smart_dm_per_conn",
            )
        ]

    def __str__(self):
        return f"{self.external_message_id} (@{self.connection.username})"
