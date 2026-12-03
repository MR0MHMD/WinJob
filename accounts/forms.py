from django import forms
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.contrib.auth import get_user_model
from advertisers.models import AdvertiserProfile
from influencers.models import InfluencerProfile
from .models import CustomUser

User = get_user_model()

# ویجت‌های مشترک
COMMON_WIDGETS = {
    'class': 'form-control bg-transparent text-light',
}


# ==================== فرم‌های ادمین ====================

class CustomUserCreationForm(forms.ModelForm):
    """
    فرم ساخت کاربر جدید در ادمین
    """
    password1 = forms.CharField(
        label='رمز عبور',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'رمز عبور قوی وارد کنید'
        })
    )
    password2 = forms.CharField(
        label='تکرار رمز عبور',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'تکرار رمز عبور'
        })
    )

    class Meta:
        model = CustomUser
        # ✅ role اضافه شد
        fields = ('phone_number', 'nickname', 'email', 'avatar', 'province', 'role')
        widgets = {
            'phone_number': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '09123456789'
            }),
            'nickname': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'نام مستعار'
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'example@gmail.com'
            }),
            'province': forms.Select(attrs={
                'class': 'form-select'
            }),
            # ✅ ویجت role اضافه شد
            'role': forms.Select(attrs={
                'class': 'form-select'
            }),
        }

    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")

        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("رمزهای عبور با یکدیگر مطابقت ندارند!")

        if len(password1) < 8:
            raise forms.ValidationError("رمز عبور باید حداقل ۸ کاراکتر باشد!")

        return password2

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])

        if commit:
            user.save()

        return user


class CustomUserChangeForm(forms.ModelForm):
    """
    فرم ویرایش کاربر در ادمین
    """
    password = ReadOnlyPasswordHashField(
        label='رمز عبور',
        help_text=(
            'رمز عبور به صورت هش شده ذخیره می‌شود و قابل مشاهده نیست. '
            'برای تغییر رمز عبور <a href="../password/">این لینک</a> را کلیک کنید.'
        )
    )

    class Meta:
        model = CustomUser
        fields = '__all__'
        widgets = {
            'phone_number': forms.TextInput(attrs={'class': 'form-control'}),
            'nickname': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'province': forms.Select(attrs={'class': 'form-select'}),
            'avatar': forms.FileInput(attrs={'class': 'form-control'}),
            # ✅ ویجت role اضافه شد
            'role': forms.Select(attrs={'class': 'form-select'}),
        }

    def clean_password(self):
        # این فیلد فقط برای نمایش است و نباید تغییر کند
        return self.initial.get("password")


# ==================== فرم‌های عمومی (برای سایت) ====================

class LoginForm(forms.Form):
    phone_number = forms.CharField(
        label='تلفن همراه',
        max_length=11,
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-light',
            'placeholder': '09123456789',
            'required': True
        })
    )
    password = forms.CharField(
        label='رمز عبور',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control form-control-light',
            'placeholder': 'رمز عبور خود را وارد کنید',
            'required': True
        })
    )


class RegistrationForm(forms.Form):
    """فرم ثبت‌نام یکپارچه و سریع وینجاب (بدون اجبار انتخاب نقش وین ادز/وین مدیا)."""

    phone_number = forms.CharField(
        max_length=11,
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-light',
            'placeholder': '09123456789',
        })
    )

    nickname = forms.CharField(
        max_length=50,
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-light',
            'placeholder': 'نام یا نام مستعار شما',
        })
    )

    password = forms.CharField(
        min_length=6,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control form-control-light',
            'placeholder': 'حداقل ۶ کاراکتر',
        })
    )

    password_confirm = forms.CharField(
        min_length=6,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control form-control-light',
            'placeholder': 'تکرار رمز عبور',
        })
    )

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm = cleaned_data.get("password_confirm")
        if password and confirm and password != confirm:
            raise forms.ValidationError("رمز عبور و تایید آن یکسان نیست")
        return cleaned_data

    def clean_phone_number(self):
        phone = (self.cleaned_data.get("phone_number") or "").strip()
        if not phone:
            raise forms.ValidationError("شماره تلفن الزامی است")
        if CustomUser.objects.filter(phone_number=phone).exists():
            raise forms.ValidationError("این شماره قبلاً ثبت شده است")
        return phone


# ==================== فرم‌های پروفایل ====================

class CustomUserForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ['nickname', 'email', 'avatar', 'sheba_code', 'province']
        widgets = {
            'nickname': forms.TextInput(attrs=COMMON_WIDGETS),
            'email': forms.EmailInput(attrs=COMMON_WIDGETS),
            'sheba_code': forms.TextInput(attrs={
                **COMMON_WIDGETS,
                'dir': 'ltr',
                'placeholder': 'شماره شبا بدون IR'
            }),
            'province': forms.Select(attrs={
                'class': 'form-select form-select-dark text-light border-secondary'
            }),
            'avatar': forms.FileInput(attrs={
                'class': 'd-none',
                'id': 'avatar-upload',
                'accept': 'image/*'
            }),
        }

    def clean_nickname(self):
        nickname = (self.cleaned_data.get("nickname") or "").strip()
        return nickname or None

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        return email or None

    def clean_sheba_code(self):
        sheba = self.cleaned_data.get("sheba_code", "")

        if not sheba:
            return None

        sheba = sheba.replace(" ", "").replace("-", "").replace("_", "").strip()
        sheba = sheba.upper()

        if sheba.startswith("IR"):
            sheba = sheba[2:]

        import re
        sheba = re.sub(r"[^0-9]", "", sheba)

        if len(sheba) != 24:
            raise forms.ValidationError("شماره شبا باید دقیقاً 24 رقم باشد.")

        return sheba


class AdvertiserProfileForm(forms.ModelForm):
    class Meta:
        model = AdvertiserProfile
        fields = ['business_name', 'category', 'description', 'website']
        widgets = {
            'business_name': forms.TextInput(attrs=COMMON_WIDGETS),
            'category': forms.Select(attrs={
                'class': 'form-select form-select-dark text-light border-secondary'
            }),
            'description': forms.Textarea(attrs={**COMMON_WIDGETS, 'rows': 4}),
            'website': forms.URLInput(attrs={**COMMON_WIDGETS, 'dir': 'ltr'}),
        }


# ==================== فرم‌های بازیابی رمز عبور ====================

class ForgotPasswordForm(forms.Form):
    phone_number = forms.CharField(
        label='تلفن همراه',
        max_length=11,
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-light',
            'placeholder': '09123456789',
            'required': True
        })
    )

    def clean_phone_number(self):
        phone = (self.cleaned_data.get("phone_number") or "").strip()
        if not phone:
            raise forms.ValidationError("شماره تلفن الزامی است")
        if not CustomUser.objects.filter(phone_number=phone).exists():
            raise forms.ValidationError("کاربری با این شماره یافت نشد")
        return phone


class ResetPasswordForm(forms.Form):
    password = forms.CharField(
        label='رمز عبور جدید',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control form-control-light',
            'placeholder': 'رمز عبور جدید خود را وارد کنید',
            'required': True
        })
    )
    password_confirm = forms.CharField(
        label='تکرار رمز عبور جدید',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control form-control-light',
            'placeholder': 'تکرار رمز عبور جدید',
            'required': True
        })
    )

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm = cleaned_data.get("password_confirm")

        if password and confirm and password != confirm:
            raise forms.ValidationError("رمز عبور و تایید آن یکسان نیست")

        if password and len(password) < 8:
            raise forms.ValidationError("رمز عبور باید حداقل ۸ کاراکتر باشد")

        return cleaned_data