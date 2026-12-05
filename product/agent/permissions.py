from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404
from .models import CustomAgent, AgentMembership


def is_agent_super_admin(user) -> bool:
    """
    مدیرعامل (CEO)، توسعه‌دهنده (DEVELOPER) و سوپریوزر همیشه به همه ایجنت‌ها
    و تمامی اقدامات مدیریتی (تأیید/رد/حذف) دسترسی کامل دارند.
    """
    if not user or not user.is_authenticated:
        return False
    return bool(user.is_superuser or getattr(user, 'is_top_manager', False))


def get_accessible_agents(user):
    """لیست ایجنت‌های قابل مشاهده برای کاربر جاری."""
    if not user or not user.is_authenticated:
        return CustomAgent.objects.none()
    if is_agent_super_admin(user):
        return CustomAgent.objects.filter(is_active=True).order_by('-created_at')
    return (
        CustomAgent.objects.filter(is_active=True, memberships__user=user)
        .distinct()
        .order_by('-created_at')
    )


def user_can_manage_agent(user, agent: CustomAgent) -> bool:
    """آیا کاربر اجازه اقدامات مدیریتی (تغییر وضعیت تحریریه / حذف رکورد) دارد؟"""
    if is_agent_super_admin(user):
        return True
    return AgentMembership.objects.filter(
        agent=agent,
        user=user,
        access_level=AgentMembership.AccessLevel.MANAGER,
    ).exists()


def get_agent_for_request(request, slug: str, require_manage: bool = False):
    """
    دریافت ایجنت با بررسی کامل دسترسی؛ در صورت نداشتن دسترسی 403 برمی‌گرداند.
    خروجی: (agent, can_manage)
    """
    agent = get_object_or_404(CustomAgent, slug=slug, is_active=True)
    if is_agent_super_admin(request.user):
        return agent, True

    membership = AgentMembership.objects.filter(agent=agent, user=request.user).first()
    if not membership:
        raise PermissionDenied('شما مجوز دسترسی به این ایجنت را ندارید.')

    can_manage = membership.access_level == AgentMembership.AccessLevel.MANAGER
    if require_manage and not can_manage:
        raise PermissionDenied('سطح دسترسی شما فقط برای مشاهده است و اجازه انجام این عملیات را ندارید.')

    return agent, can_manage
