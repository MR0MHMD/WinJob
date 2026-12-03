# support/mixins.py
"""
سیستم کنترل دسترسی پنل مدیریت و پشتیبانی وینجاب (Support v2)

قوانین قطعی دسترسی:
- TopManagerRequiredMixin: فقط مدیرعامل (CEO) و توسعه‌دهنده (Developer) -> دسترسی کامل به کل سیستم + همه داشبوردهای مالی.
- WindirectMonitoringMixin: مدیرعامل + توسعه‌دهنده + شریک تجاری وین دایرکت (فقط مانیتورینگ، هرگز مالی!).
- LineFinanceMixin: فقط مدیرعامل و توسعه‌دهنده (شریک تجاری وین دایرکت 403 می‌گیرد).
- ForwardMonitoringMixin: فقط مدیرعامل و توسعه‌دهنده.
- PublishManagerRequiredMixin / ContentManagerRequiredMixin / RegionalFilterMixin: برای وین ادز و وین مدیا.
"""

from django.contrib.auth.mixins import UserPassesTestMixin
from django.core.exceptions import PermissionDenied

from accounts.models import CustomUser
from .utils import scope_support_queryset


class BaseSupportMixin(UserPassesTestMixin):
    """پایه دسترسی به پنل مدیریت/ساپورت."""

    def get_queryset(self):
        return scope_support_queryset(self.request.user, super().get_queryset())

    def test_func(self):
        user = self.request.user
        return bool(user.is_authenticated and user.has_support_access)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        raise PermissionDenied("شما به این بخش دسترسی ندارید.")


class TopManagerRequiredMixin(BaseSupportMixin):
    """فقط مدیرعامل و توسعه‌دهنده (دفتر مرکزی، مالی کل و مالی تک‌تک لاین‌ها)."""

    def test_func(self):
        if not super().test_func():
            return False
        return bool(self.request.user.is_top_manager)


class WindirectMonitoringMixin(BaseSupportMixin):
    """
    مانیتورینگ لاین وین دایرکت:
    - مدیرعامل و توسعه‌دهنده: دسترسی کامل
    - شریک تجاری وین دایرکت (is_windirect_partner): فقط مانیتورینگ (بدون دسترسی به مالی)
    """

    def test_func(self):
        if not super().test_func():
            return False
        user = self.request.user
        return bool(user.is_top_manager or user.is_windirect_partner)


class ForwardMonitoringMixin(BaseSupportMixin):
    """
    مانیتورینگ لاین وین فوروارد:
    - مدیرعامل و توسعه‌دهنده: دسترسی کامل
    - شریک تجاری وین فوروارد (is_winforward_partner): فقط مانیتورینگ (بدون دسترسی به مالی)
    """

    def test_func(self):
        if not super().test_func():
            return False
        user = self.request.user
        return bool(user.is_top_manager or user.is_winforward_partner)


class LineFinanceMixin(TopManagerRequiredMixin):
    """داشبورد مالی هر لاین (اکیداً فقط مدیرعامل و توسعه‌دهنده؛ شریک تجاری مسدود است)."""
    pass


class ContentManagerRequiredMixin(BaseSupportMixin):
    """مدیرعامل + توسعه‌دهنده + مدیر تولید محتوا + مدیر استانی."""

    def test_func(self):
        if not super().test_func():
            return False
        return self.request.user.role in [
            CustomUser.Role.CEO,
            CustomUser.Role.DEVELOPER,
            CustomUser.Role.CONTENT_MANAGER,
            CustomUser.Role.REGIONAL_MANAGER,
        ]


class PublishManagerRequiredMixin(BaseSupportMixin):
    """مدیرعامل + توسعه‌دهنده + مدیر نشر + مدیر انسان‌رسانه + مدیر استانی."""

    def test_func(self):
        if not super().test_func():
            return False
        return self.request.user.role in [
            CustomUser.Role.CEO,
            CustomUser.Role.DEVELOPER,
            CustomUser.Role.PUBLISH_MANAGER,
            CustomUser.Role.HUMAN_MEDIA_MANAGER,
            CustomUser.Role.REGIONAL_MANAGER,
        ]


class RegionalFilterMixin:
    """فیلتر خودکار استانی برای مدیران استانی."""

    province_field_path = None

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_regional_manager and self.province_field_path:
            if not user.province_id:
                return qs.none()
            qs = qs.filter(**{self.province_field_path: user.province})
        return qs


class RegionalFilterComplexMixin:
    """فیلتر استانی پیچیده با Q object."""

    province_q_object = None

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_regional_manager and self.province_q_object:
            if not user.province_id:
                return qs.none()
            qs = qs.filter(self.province_q_object(user.province))
        return qs


class SupportDashboardMixin(BaseSupportMixin):
    pass


SupportRequiredMixin = BaseSupportMixin
SuperUserRequiredMixin = TopManagerRequiredMixin
