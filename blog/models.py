import math
import os
import re
from uuid import uuid4

from django.db import models
from django.urls import reverse
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _
from django_jalali.db import models as jmodels


def _safe_slug_folder(raw_slug: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", (raw_slug or "").strip().lower()).strip("-")
    return cleaned[:120] or f"post-{uuid4().hex[:8]}"


def _safe_filename(filename: str, prefix: str = "img") -> str:
    base = os.path.basename(filename or "")
    stem, ext = os.path.splitext(base)
    ext = re.sub(r"[^a-zA-Z0-9.]", "", ext.lower()) or ".webp"
    safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "-", stem.lower()).strip("-")[:60]
    if not safe_stem:
        safe_stem = f"{prefix}-{uuid4().hex[:8]}"
    return f"{safe_stem}{ext}"


def post_cover_upload_to(instance, filename: str) -> str:
    """ذخیره تصویر کاور داخل پوشه اختصاصی اسلاگ مقاله: blog/posts/<slug>/<filename>"""
    folder = _safe_slug_folder(getattr(instance, "slug", ""))
    return f"blog/posts/{folder}/{_safe_filename(filename, prefix='cover')}"


def post_media_upload_to(instance, filename: str) -> str:
    """ذخیره تصاویر و گیف‌های میانی داخل پوشه اختصاصی اسلاگ مقاله: blog/posts/<slug>/<filename>"""
    post_slug = getattr(getattr(instance, "post", None), "slug", "")
    folder = _safe_slug_folder(post_slug)
    return f"blog/posts/{folder}/{_safe_filename(filename, prefix='media')}"


def strip_markdown_plain(text: str) -> str:
    """حذف نشانه‌گذاری مارک‌داون برای ساخت خلاصه تمیز و محاسبه زمان مطالعه."""
    s = str(text or "")
    s = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"```[\s\S]*?```", " ", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"^[#>\-\*\+\s|:=]+", " ", s, flags=re.MULTILINE)
    s = re.sub(r"[*_~`]+", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def estimate_read_time(content: str) -> int:
    plain = strip_markdown_plain(content)
    words = len(plain.split())
    return max(1, math.ceil(words / 180))


class PublishedManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(status=Post.Status.PUBLISHED)


class BlogCategory(models.Model):
    name = models.CharField(_("نام دسته‌بندی"), max_length=150, unique=True)
    slug = models.SlugField(_("اسلاگ"), max_length=120, unique=True)
    description = models.CharField(_("توضیح کوتاه"), max_length=300, blank=True, default="")
    icon = models.CharField(_("آیکون Bootstrap"), max_length=60, blank=True, default="bi-journal-text")
    order = models.PositiveSmallIntegerField(_("ترتیب نمایش"), default=0)

    class Meta:
        verbose_name = _("دسته‌بندی بلاگ")
        verbose_name_plural = _("دسته‌بندی‌های بلاگ")
        ordering = ["order", "id"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name, allow_unicode=False) or f"cat-{uuid4().hex[:8]}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class BlogTags(models.Model):
    name = models.CharField(_("نام برچسب"), max_length=120, unique=True)
    slug = models.SlugField(_("اسلاگ"), max_length=120, unique=True)

    class Meta:
        verbose_name = _("برچسب بلاگ")
        verbose_name_plural = _("برچسب‌های بلاگ")
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name, allow_unicode=False) or f"tag-{uuid4().hex[:8]}"
            candidate = base[:110]
            counter = 2
            while BlogTags.objects.exclude(pk=self.pk).filter(slug=candidate).exists():
                candidate = f"{base[:100]}-{counter}"
                counter += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Post(models.Model):
    class Status(models.TextChoices):
        DRAFT = "0", _("پیش‌نویس")
        PUBLISHED = "1", _("منتشرشده")
        REJECTED = "-1", _("بایگانی‌شده")

    title = models.CharField(_("عنوان مقاله"), max_length=220)
    slug = models.SlugField(_("اسلاگ (آدرس URL)"), max_length=180, unique=True)
    excerpt = models.TextField(_("خلاصه کوتاه"), max_length=420, blank=True, default="")
    meta_description = models.CharField(_("توضیحات متا (سئو)"), max_length=170, blank=True, default="")
    content = models.TextField(_("متن مقاله (Markdown)"))
    image = models.ImageField(_("تصویر کاور"), upload_to=post_cover_upload_to, null=True, blank=True)
    read_time = models.PositiveSmallIntegerField(
        _("زمان مطالعه (دقیقه)"),
        default=0,
        help_text=_("اگر ۰ باشد به‌صورت خودکار از روی متن محاسبه می‌شود."),
    )
    views_count = models.PositiveIntegerField(_("تعداد بازدید"), default=0)
    is_featured = models.BooleanField(_("مقاله ویژه"), default=False)
    category = models.ForeignKey(
        BlogCategory,
        on_delete=models.SET_NULL,
        related_name="posts",
        null=True,
        blank=True,
        verbose_name=_("دسته‌بندی"),
    )
    tags = models.ManyToManyField(
        BlogTags,
        related_name="posts",
        blank=True,
        verbose_name=_("برچسب‌ها"),
    )
    status = models.CharField(
        _("وضعیت انتشار"),
        max_length=2,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    created_at = jmodels.jDateTimeField(_("تاریخ انتشار"), auto_now_add=True)
    updated_at = jmodels.jDateTimeField(_("آخرین ویرایش"), auto_now=True)

    objects = models.Manager()
    published = PublishedManager()

    class Meta:
        verbose_name = _("مقاله")
        verbose_name_plural = _("مقالات")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-created_at"]),
            models.Index(fields=["is_featured", "status"]),
        ]

    def comment_count(self) -> int:
        return self.comments.filter(is_active=True).count()

    @property
    def short_excerpt(self) -> str:
        if self.excerpt and self.excerpt.strip():
            return self.excerpt.strip()
        plain = strip_markdown_plain(self.content)
        return (plain[:210].rstrip() + "…") if len(plain) > 210 else plain

    @property
    def seo_description(self) -> str:
        if self.meta_description and self.meta_description.strip():
            return self.meta_description.strip()
        return self.short_excerpt[:160]

    def get_absolute_url(self) -> str:
        return reverse("blog:detail", args=[self.id, self.slug])

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title, allow_unicode=False) or f"post-{uuid4().hex[:8]}"
            candidate = base[:165]
            counter = 2
            while Post.objects.exclude(pk=self.pk).filter(slug=candidate).exists():
                candidate = f"{base[:155]}-{counter}"
                counter += 1
            self.slug = candidate
        else:
            self.slug = _safe_slug_folder(self.slug)

        if not self.read_time or self.read_time < 1:
            self.read_time = estimate_read_time(self.content)

        if not self.excerpt and self.content:
            plain = strip_markdown_plain(self.content)
            self.excerpt = (plain[:280].rstrip() + "…") if len(plain) > 280 else plain

        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class PostMedia(models.Model):
    """تصاویر، اینفوگرافیک‌ها و گیف‌های میانی هر مقاله داخل پوشه اختصاصی اسلاگ همان پست."""

    post = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="media_files",
        verbose_name=_("مقاله"),
    )
    file = models.FileField(_("فایل رسانه"), upload_to=post_media_upload_to)
    alt_text = models.CharField(_("متن جایگزین (Alt)"), max_length=200, blank=True, default="")
    created_at = jmodels.jDateTimeField(_("تاریخ آپلود"), auto_now_add=True)

    class Meta:
        verbose_name = _("رسانه مقاله")
        verbose_name_plural = _("رسانه‌های مقاله")
        ordering = ["-created_at"]

    @property
    def filename(self) -> str:
        return os.path.basename(self.file.name) if self.file else ""

    @property
    def markdown_snippet(self) -> str:
        alt = (self.alt_text or self.post.title or "تصویر مقاله").replace("]", "").strip()
        url = self.file.url if self.file else ""
        return f"![{alt}]({url})"

    def __str__(self):
        return f"{self.post.slug} / {self.filename}"


class PostComments(models.Model):
    """نظرات کاربران لاگین‌شده روی مقالات (انتشار مستقیم و پشتیبانی از پاسخ تودرتو)."""

    user = models.ForeignKey(
        "accounts.CustomUser",
        on_delete=models.CASCADE,
        related_name="post_comments",
        verbose_name=_("کاربر"),
    )
    post = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="comments",
        verbose_name=_("مقاله"),
    )
    content = models.TextField(_("متن دیدگاه"), max_length=1500)
    parent_comment = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="replies",
        verbose_name=_("پاسخ به"),
    )
    is_active = models.BooleanField(_("فعال"), default=True, db_index=True)
    created_at = jmodels.jDateTimeField(_("تاریخ ثبت"), auto_now_add=True)

    class Meta:
        verbose_name = _("دیدگاه مقاله")
        verbose_name_plural = _("دیدگاه‌های مقاله")
        ordering = ["-created_at"]

    @property
    def display_name(self) -> str:
        nickname = (getattr(self.user, "nickname", "") or "").strip()
        if nickname:
            return nickname
        full = ""
        if hasattr(self.user, "get_full_name"):
            full = (self.user.get_full_name() or "").strip()
        return full or "کاربر وینجاب"

    def __str__(self):
        return f"{self.post.title[:40]} - {self.display_name}"
