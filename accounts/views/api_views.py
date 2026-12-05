import json
from math import ceil

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..services.registration_service import RegistrationService


@login_required
def delete_account(request):
    """ویو برای حذف حساب کاربری."""
    if request.method == "POST":
        user = request.user
        user.delete()
        messages.success(request, "حساب کاربری شما با موفقیت حذف شد.")
        return redirect("core:home")
    return HttpResponseForbidden("Only POST requests are allowed.")


@login_required
def dashboard_router(request):
    """
    میز کار یکپارچه وینجاب (WinJob 360° Command Center):
    نمایش متوازن و برابر هر ۵ محصول وینجاب + نمودار گردش مالی ۶ ماهه + آخرین تراکنش‌ها، اعلان‌ها و تیکت‌ها.
    """
    user = request.user
    now = timezone.now()

    # ۱) وضعیت زنده وین دایرکت
    wd_active = None
    wd_days_left = 0
    wd_pages_connected = 0
    wd_can_trial = False
    wd_plan_name = ""
    try:
        from product.direct.connections.models import InstagramConnection
        from product.direct.subscriptions.services import account_for, as_datetime, current_period

        wd_acc = account_for(user)
        wd_active = current_period(user, now=now)
        wd_can_trial = wd_acc.trial_used_at is None and wd_acc.first_paid_at is None
        if wd_active is not None:
            wd_plan_name = wd_active.plan_name or "اشتراک فعال"
            wd_days_left = max(
                0,
                ceil((as_datetime(wd_active.ends_at) - now).total_seconds() / 86400),
            )
        wd_pages_connected = InstagramConnection.objects.filter(
            owner=user,
            status=InstagramConnection.Status.CONNECTED,
        ).count()
    except Exception:
        pass

    # ۲) وضعیت زنده وین فوروارد
    wf_tokens = 0
    wf_channels = 0
    wf_jobs_count = 0
    try:
        from product.forward.broadcast.models import BroadcastChannel, BroadcastJob
        from product.forward.subscriptions.models import ForwardSubscriptionAccount

        fwd_acc = ForwardSubscriptionAccount.objects.filter(user=user).first()
        if fwd_acc is not None:
            wf_tokens = int(fwd_acc.token_balance or 0)
        wf_channels = BroadcastChannel.objects.filter(user=user, is_active=True).count()
        wf_jobs_count = BroadcastJob.objects.filter(user=user).count()
    except Exception:
        pass

    # ۳) وضعیت زنده وین ادز
    wa_campaigns_count = 0
    wa_channels_count = 0
    try:
        if getattr(user, "is_advertiser", False):
            from campaigns.models import Campaign
            wa_campaigns_count = Campaign.objects.filter(advertiser__user=user).count()
        if getattr(user, "is_influencer", False):
            from influencers.models import Channel
            wa_channels_count = Channel.objects.filter(influencer__user=user, is_active=True).count()
    except Exception:
        pass

    # ۴) وضعیت زنده وین مدیا
    wm_orders_count = 0
    wm_team_name = ""
    try:
        if getattr(user, "is_team_member", False) and getattr(user, "team_member", None):
            wm_team_name = user.team_member.team.name
            from content_team.models import ContentOrder
            wm_orders_count = ContentOrder.objects.filter(team=user.team_member.team).count()
        else:
            from content_team.models import ContentOrder
            wm_orders_count = ContentOrder.objects.filter(advertiser__user=user).count()
    except Exception:
        pass

    # ۵) وضعیت زنده وین مارکت
    wmk_orders_count = 0
    try:
        from market.models import Order as MarketOrder
        wmk_orders_count = MarketOrder.objects.filter(user=user).count()
    except Exception:
        pass

    # ۶) آمار مشترک مالی، نمودار ۶ ماهه و آخرین تراکنش‌ها
    wallet_balance = 0
    invoices_count = 0
    open_tickets_count = 0
    recent_transactions = []
    recent_notifications = []
    recent_tickets = []
    unread_notif_count = 0
    total_expense_6m = 0
    total_income_6m = 0

    JALALI_MONTHS = [
        "", "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
        "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
    ]
    chart_labels = []
    chart_expenses = []
    chart_incomes = []

    try:
        wallet = getattr(user, "wallet", None)
        if wallet is not None:
            wallet_balance = int(wallet.balance or 0)
    except Exception:
        pass

    try:
        from payment.models import Invoice, Transaction
        import jdatetime

        invoices_count = Invoice.objects.filter(user=user).count()
        recent_transactions = list(
            Transaction.objects.filter(user=user).order_by("-created_at")[:15]
        )

        # ساخت ۶ ماه اخیر شمسی برای نمودار گردش مالی
        j_now = jdatetime.date.today()
        month_keys = []
        y, m = j_now.year, j_now.month
        for _ in range(6):
            month_keys.append((y, m))
            m -= 1
            if m == 0:
                m = 12
                y -= 1
        month_keys.reverse()

        exp_map = {k: 0 for k in month_keys}
        inc_map = {k: 0 for k in month_keys}

        tx_qs = Transaction.objects.filter(
            user=user,
            status=Transaction.Status.SUCCESS,
        ).order_by("-created_at")[:250]

        for tx in tx_qs:
            dt = tx.created_at
            if not dt:
                continue
            key = (dt.year, dt.month)
            if key in exp_map:
                amt = int(tx.amount or 0)
                if tx.is_income:
                    inc_map[key] += amt
                    total_income_6m += amt
                else:
                    exp_map[key] += amt
                    total_expense_6m += amt

        for yr, mo in month_keys:
            chart_labels.append(f"{JALALI_MONTHS[mo]} {str(yr)[-2:]}")
            chart_expenses.append(exp_map[(yr, mo)])
            chart_incomes.append(inc_map[(yr, mo)])
    except Exception:
        if not chart_labels:
            chart_labels = ["ماه ۱", "ماه ۲", "ماه ۳", "ماه ۴", "ماه ۵", "ماه ۶"]
            chart_expenses = [0, 0, 0, 0, 0, 0]
            chart_incomes = [0, 0, 0, 0, 0, 0]

    try:
        from tickets.models import Ticket
        open_tickets_count = Ticket.objects.filter(user=user).exclude(status="closed").count()
        recent_tickets = list(Ticket.objects.filter(user=user).order_by("-created_at")[:10])
    except Exception:
        pass

    try:
        from notifications.models import Notification
        unread_notif_count = Notification.objects.filter(user=user, is_read=False).count()
        recent_notifications = list(Notification.objects.filter(user=user).order_by("-created_at")[:12])
    except Exception:
        pass

    has_winagent_access = False
    winagent_count = 0
    single_agent = None
    try:
        from product.agent.permissions import get_accessible_agents, is_agent_super_admin
        _user_agents = list(get_accessible_agents(user))
        _is_agent_super = is_agent_super_admin(user)
        has_winagent_access = bool(_user_agents or _is_agent_super)
        winagent_count = len(_user_agents)
        if len(_user_agents) == 1 and not _is_agent_super:
            single_agent = _user_agents[0]
    except Exception:
        pass

    context = {
        "noindex": True,
        "has_winagent_access": has_winagent_access,
        "winagent_count": winagent_count,
        "single_agent": single_agent,
        "wd_active": wd_active,
        "wd_plan_name": wd_plan_name,
        "wd_days_left": wd_days_left,
        "wd_pages_connected": wd_pages_connected,
        "wd_can_trial": wd_can_trial,
        "wf_tokens": wf_tokens,
        "wf_channels": wf_channels,
        "wf_jobs_count": wf_jobs_count,
        "wa_campaigns_count": wa_campaigns_count,
        "wa_channels_count": wa_channels_count,
        "wm_orders_count": wm_orders_count,
        "wm_team_name": wm_team_name,
        "wmk_orders_count": wmk_orders_count,
        "wallet_balance": wallet_balance,
        "invoices_count": invoices_count,
        "open_tickets_count": open_tickets_count,
        "unread_notif_count": unread_notif_count,
        "total_expense_6m": total_expense_6m,
        "total_income_6m": total_income_6m,
        "recent_transactions": recent_transactions,
        "recent_notifications": recent_notifications,
        "recent_tickets": recent_tickets,
        "hub_chart_labels_json": json.dumps(chart_labels, ensure_ascii=False),
        "hub_chart_expenses_json": json.dumps(chart_expenses),
        "hub_chart_incomes_json": json.dumps(chart_incomes),
        "can_withdraw": user.can_withdraw_wallet,
        "is_windirect_affiliate": user.is_windirect_affiliate,
    }
    return render(request, "accounts/pages/workspace_hub.html", context)


@login_required
@require_POST
def activate_service_role(request):
    """
    فعال‌سازی در لحظه (On-Demand) پروفایل‌های وین ادز (تبلیغ‌دهنده / ناشر) یا وین مدیا (تیم تولید محتوا)
    از داخل میز کار وینجاب بدون نیاز به ثبت‌نام مجدد.
    """
    service_role = (request.POST.get("service_role") or "").strip()
    user = request.user

    try:
        if service_role == "advertiser":
            RegistrationService.activate_advertiser_profile(user)
            messages.success(request, "پنل تبلیغ‌دهنده وین ادز برای حساب شما فعال شد.")
            return redirect("advertisers:dashboard")

        if service_role == "influencer":
            RegistrationService.activate_influencer_profile(user)
            messages.success(request, "پنل ناشر وین ادز برای حساب شما فعال شد.")
            return redirect("influencers:dashboard")

        if service_role == "content_team":
            create_new = request.POST.get("create_new_team") == "on"
            team_name = request.POST.get("team_name") or ""
            team_slug = request.POST.get("team_slug") or ""
            member, is_join_req = RegistrationService.activate_content_team_profile(
                user,
                create_new_team=create_new,
                team_name=team_name,
                team_slug=team_slug,
            )
            if is_join_req:
                messages.info(request, "درخواست عضویت شما به مدیر تیم ارسال شد و پس از تایید فعال می‌شود.")
                return redirect("accounts:dashboard_router")
            messages.success(request, "پنل تیم تولید محتوای وین مدیا برای حساب شما فعال شد.")
            return redirect("content_team:dashboard")

        messages.error(request, "سرویس انتخاب‌شده معتبر نیست.")
    except ValueError as err:
        messages.error(request, str(err))
    except Exception:
        messages.error(request, "خطایی در فعال‌سازی سرویس رخ داد. لطفاً دوباره تلاش کنید.")

    return redirect("accounts:dashboard_router")
