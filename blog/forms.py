import os
import re

from django import forms
from .models import BlogCategory, Post, PostComments, PostMedia

ALLOWED_MEDIA_EXTENSIONS = {".webp", ".gif", ".png", ".jpg", ".jpeg"}
MAX_MEDIA_SIZE_BYTES = 12 * 1024 * 1024  # 12 MB


class PostCommentForm(forms.ModelForm):
    """فرم ثبت دیدگاه برای کاربران لاگین‌شده."""

    class Meta:
        model = PostComments
        fields = ("content",)
        widgets = {
            "content": forms.Textarea(
                attrs={
                    "class": "wj-blog-textarea",
                    "rows": 3,
                    "maxlength": 1500,
                    "placeholder": "دیدگاه، تجربه یا سوال خود را بنویسید...",
                }
            )
        }

    def clean_content(self):
        value = (self.cleaned_data.get("content") or "").strip()
        if len(value) < 3:
            raise forms.ValidationError("متن دیدگاه باید حداقل ۳ کاراکتر باشد.")
        if len(value) > 1500:
            raise forms.ValidationError("متن دیدگاه نباید بیشتر از ۱۵۰۰ کاراکتر باشد.")
        return value


class StudioPostForm(forms.ModelForm):
    """فرم اختصاصی انتشار و ویرایش مقاله در استودیوی سوپریوزر."""

    tags_payload = forms.CharField(
        required=False,
        widget=forms.HiddenInput(attrs={"id": "wjTagsPayload"}),
    )

    class Meta:
        model = Post
        fields = (
            "title",
            "slug",
            "category",
            "status",
            "is_featured",
            "read_time",
            "excerpt",
            "meta_description",
            "image",
            "content",
        )
        widgets = {
            "title": forms.TextInput(
                attrs={
                    "class": "wj-studio-input wj-studio-input-lg",
                    "placeholder": "عنوان جذاب و سئوپسند مقاله...",
                }
            ),
            "slug": forms.TextInput(
                attrs={
                    "class": "wj-studio-input",
                    "dir": "ltr",
                    "placeholder": "instagram-auto-dm-meta-rules-2026",
                }
            ),
            "category": forms.Select(attrs={"class": "wj-studio-select"}),
            "status": forms.Select(attrs={"class": "wj-studio-select"}),
            "is_featured": forms.CheckboxInput(attrs={"class": "wj-switch-input"}),
            "read_time": forms.NumberInput(
                attrs={
                    "class": "wj-studio-input",
                    "min": 0,
                    "max": 90,
                    "placeholder": "۰ = محاسبه خودکار",
                }
            ),
            "excerpt": forms.Textarea(
                attrs={
                    "class": "wj-studio-textarea",
                    "rows": 3,
                    "maxlength": 420,
                    "placeholder": "خلاصه ۲ تا ۳ خطی برای کارت مقاله (در صورت خالی بودن خودکار ساخته می‌شود)...",
                }
            ),
            "meta_description": forms.TextInput(
                attrs={
                    "class": "wj-studio-input",
                    "maxlength": 170,
                    "placeholder": "توضیحات متا برای نمایش در نتایج گوگل (ایده‌آل: ۱۳۰ تا ۱۶۰ کاراکتر)...",
                }
            ),
            "image": forms.ClearableFileInput(
                attrs={"class": "wj-hidden-file-input", "accept": ".webp,.jpg,.jpeg,.png"}
            ),
            "content": forms.Textarea(
                attrs={
                    "class": "wj-studio-md-textarea",
                    "rows": 24,
                    "placeholder": "متن مقاله را با فرمت Markdown بنویسید... (حتی می‌توانید تصویر را مستقیم روی همین کادر بکشید و رها کنید)",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = BlogCategory.objects.all()
        self.fields["category"].empty_label = "انتخاب دسته‌بندی..."
        self.fields["read_time"].required = False

    def clean_slug(self):
        raw = (self.cleaned_data.get("slug") or "").strip().lower()
        raw = re.sub(r"[^a-z0-9-]+", "-", raw).strip("-")
        if not raw:
            raise forms.ValidationError("لطفاً اسلاگ انگلیسی مقاله را وارد کنید.")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", raw):
            raise forms.ValidationError("اسلاگ فقط باید شامل حروف کوچک انگلیسی، عدد و خط تیره (-) باشد.")
        qs = Post.objects.filter(slug=raw)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("مقاله‌ای با این اسلاگ قبلاً ثبت شده است.")
        return raw

    def clean_read_time(self):
        val = self.cleaned_data.get("read_time")
        return val or 0


class StudioMediaUploadForm(forms.ModelForm):
    class Meta:
        model = PostMedia
        fields = ("file", "alt_text")

    def clean_file(self):
        f = self.cleaned_data.get("file")
        if not f:
            raise forms.ValidationError("فایل تصویر انتخاب نشده است.")
        ext = os.path.splitext(f.name or "")[1].lower()
        if ext not in ALLOWED_MEDIA_EXTENSIONS:
            raise forms.ValidationError("فرمت‌های مجاز: webp، gif، png، jpg")
        if f.size > MAX_MEDIA_SIZE_BYTES:
            raise forms.ValidationError("حداکثر حجم مجاز هر فایل ۱۲ مگابایت است.")
        return f
