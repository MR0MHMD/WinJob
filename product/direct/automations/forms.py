"""فرم‌های استودیوی پاسخ هوشمند وین دایرکت."""

from django import forms

from product.direct.automations.models import Automation
from product.direct.connections.models import InstagramConnection


class AutomationForm(forms.ModelForm):
    """فرم اصلی ساخت/ویرایش پاسخ هوشمند (پست، استوری و دایرکت)."""

    class Meta:
        model = Automation
        fields = (
            "connection",
            "name",
            "target_type",
            "post_media_id",
            "post_is_simulated",
            "match_type",
            "reply_channel",
            "opening_prompt_text",
            "opening_prompt_button",
            "follow_mode",
            "follow_invite_text",
            "require_follow",
            "follow_prompt_text",
            "follow_prompt_button",
            "append_auto_label",
            "direct_message_kind",
            "direct_message_text",
        )
        widgets = {
            "connection": forms.Select(attrs={"class": "form-select form-control-light wd-select"}),
            "name": forms.TextInput(
                attrs={
                    "class": "form-control form-control-light wd-input",
                    "placeholder": "مثلاً: ارسال کاتالوگ و قیمت محصول",
                }
            ),
            "target_type": forms.HiddenInput(),
            "post_media_id": forms.HiddenInput(),
            "post_is_simulated": forms.HiddenInput(),
            "match_type": forms.Select(attrs={"class": "form-select form-control-light wd-select"}),
            "reply_channel": forms.HiddenInput(),
            "opening_prompt_text": forms.Textarea(
                attrs={
                    "class": "form-control form-control-light wd-input",
                    "rows": 2,
                    "placeholder": "برای دریافت محتوا روی دکمه زیر بزنید 👇",
                    "maxlength": 500,
                }
            ),
            "opening_prompt_button": forms.TextInput(
                attrs={
                    "class": "form-control form-control-light wd-input",
                    "placeholder": "مثلاً: دریافت محتوا",
                    "maxlength": 50,
                }
            ),
            "follow_mode": forms.HiddenInput(),
            "follow_invite_text": forms.Textarea(
                attrs={
                    "class": "form-control form-control-light wd-input",
                    "rows": 2,
                    "placeholder": "اگر این محتوا برات مفید بود، خوشحال می‌شیم پیجمون رو فالو کنی 🤍",
                    "maxlength": 300,
                }
            ),
            "require_follow": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "follow_prompt_text": forms.Textarea(
                attrs={
                    "class": "form-control form-control-light wd-input",
                    "rows": 2,
                    "placeholder": "مثلاً: لطفاً اول پیجمون رو فالو کن 🙃",
                    "maxlength": 500,
                }
            ),
            "follow_prompt_button": forms.TextInput(
                attrs={
                    "class": "form-control form-control-light wd-input",
                    "placeholder": "مثلاً: فالو کردم",
                    "maxlength": 50,
                }
            ),
            "append_auto_label": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "direct_message_kind": forms.HiddenInput(),
            "direct_message_text": forms.HiddenInput(),
        }

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["connection"].queryset = InstagramConnection.objects.filter(
            owner=owner,
            status=InstagramConnection.Status.CONNECTED,
        )
        if self.instance and self.instance.pk and self.instance.connection_id:
            if not self.fields["connection"].queryset.filter(pk=self.instance.connection_id).exists():
                self.fields["connection"].queryset = (
                    self.fields["connection"].queryset
                    | InstagramConnection.objects.filter(pk=self.instance.connection_id)
                )

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if not name:
            raise forms.ValidationError("نام پاسخ هوشمند را وارد کنید.")
        return name


class SimulationForm(forms.Form):
    """فرم شبیه‌سازی قدیمی (نگه‌داری جهت سازگاری مسیرهای موجود)."""

    connection = forms.ModelChoiceField(
        queryset=InstagramConnection.objects.none(),
        label="حساب اینستاگرام",
        widget=forms.Select(attrs={"class": "form-select form-control-light"}),
    )
    media_id = forms.CharField(
        label="شناسه پست",
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control form-control-light"}),
    )
    comment_id = forms.CharField(
        label="شناسه کامنت",
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control form-control-light"}),
    )
    text = forms.CharField(
        label="متن کامنت",
        max_length=2000,
        widget=forms.Textarea(attrs={"class": "form-control form-control-light", "rows": 3}),
    )
    assume_followed = forms.BooleanField(
        label="فرض کن کاربر پیج را فالو کرده است",
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["connection"].queryset = InstagramConnection.objects.filter(
            owner=owner,
            status=InstagramConnection.Status.CONNECTED,
        )
