from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from ..forms import ForgotPasswordForm, LoginForm, RegistrationForm, ResetPasswordForm
from ..models import OTPRequest
from ..services.otp_service import OTPGhasedakService
from ..utils.otp_utils import handle_ajax_login, handle_password_login


def _extract_safe_next_url(request) -> str:
    """پارامتر next را به‌صورت امن از GET، POST یا session استخراج و اعتبارسنجی می‌کند."""
    raw = (
        request.POST.get("next")
        or request.GET.get("next")
        or request.session.get("next_url")
        or ""
    ).strip()
    if raw and url_has_allowed_host_and_scheme(
        url=raw,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return raw
    return ""


def _default_post_auth_url() -> str:
    return reverse("accounts:dashboard_router")


def register_view(request):
    """صفحه ثبت‌نام یکپارچه وینجاب با حفظ کامل پارامتر next تا پس از تایید OTP."""
    next_url = _extract_safe_next_url(request)
    if next_url:
        request.session["next_url"] = next_url

    if request.user.is_authenticated:
        return redirect(next_url or _default_post_auth_url())

    if request.method != "POST":
        form = RegistrationForm()
        return render(
            request,
            "accounts/forms/register.html",
            {"register_form": form, "next_url": next_url, "noindex": True},
        )

    form = RegistrationForm(request.POST)

    if not form.is_valid():
        for field, errors in form.errors.items():
            for error in errors:
                messages.error(request, str(error))
        return render(
            request,
            "accounts/forms/register.html",
            {"register_form": form, "next_url": next_url, "noindex": True},
        )

    phone_number = form.cleaned_data["phone_number"]
    nickname = form.cleaned_data["nickname"]

    request.session["register_data"] = {
        "phone_number": phone_number,
        "nickname": nickname,
        "password": form.cleaned_data["password"],
        "role": "basic",
    }

    service = OTPGhasedakService()
    otp_obj, success, message, remaining_time = service.send_otp(
        phone_number=phone_number,
        otp_type=OTPRequest.OTPType.REGISTER,
        nickname=nickname,
    )

    if not success:
        messages.error(request, message)
        return render(
            request,
            "accounts/forms/register.html",
            {"register_form": form, "next_url": next_url, "noindex": True},
        )

    request.session["otp_sent_at"] = timezone.now().isoformat()
    request.session["otp_remaining"] = remaining_time

    return redirect("accounts:verify_otp")


def login_view(request):
    """صفحه ورود یکپارچه با حفظ ۱۰۰٪ پارامتر next برای هر دو روش رمز عبور و OTP."""
    next_url = _extract_safe_next_url(request)
    if next_url:
        request.session["next_url"] = next_url

    if request.user.is_authenticated:
        return redirect(next_url or _default_post_auth_url())

    if request.method == "GET":
        form = LoginForm()
        return render(
            request,
            "accounts/forms/login.html",
            {"login_form": form, "next_url": next_url, "noindex": True},
        )

    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"

    if is_ajax:
        return handle_ajax_login(request)
    return handle_password_login(request)


def logout_view(request):
    """خروج از حساب کاربری"""
    logout(request)
    messages.success(request, "با موفقیت از حساب خود خارج شدید.")
    return redirect("core:home")


def verify_otp_view(request):
    """نمایش صفحه تایید OTP برای ورود، ثبت‌نام یا بازیابی رمز."""
    login_data = request.session.get("login_otp_data")
    register_data = request.session.get("register_data")
    reset_data = request.session.get("password_reset_data")

    if login_data:
        phone_number = login_data["phone_number"]
        otp_purpose = "login"
    elif register_data:
        phone_number = register_data["phone_number"]
        otp_purpose = "register"
    elif reset_data:
        phone_number = reset_data["phone_number"]
        otp_purpose = "reset_password"
    else:
        messages.error(request, "اطلاعات جلسه یافت نشد. لطفاً دوباره تلاش کنید.")
        return redirect("accounts:login")

    return render(
        request,
        "accounts/forms/verify_otp.html",
        {
            "phone_number": phone_number,
            "otp_purpose": otp_purpose,
        },
    )


def forgot_password_view(request):
    """صفحه ورود شماره موبایل برای بازیابی رمز."""
    form = ForgotPasswordForm()

    if request.method == "POST":
        form = ForgotPasswordForm(request.POST)
        if form.is_valid():
            phone_number = form.cleaned_data["phone_number"]
            request.session["forgot_password_phone"] = phone_number

    return render(
        request,
        "accounts/forms/forgot_password.html",
        {"form": form},
    )


def reset_password_view(request):
    """صفحه وارد کردن رمز جدید (بعد از تایید OTP)."""
    if not request.session.get("password_reset_verified"):
        messages.error(request, "لطفاً ابتدا کد تایید را وارد کنید")
        return redirect("accounts:forgot_password")

    form = ResetPasswordForm()
    return render(
        request,
        "accounts/forms/reset_password.html",
        {"form": form},
    )