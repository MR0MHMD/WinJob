"""تست‌های خودکار فاز ۸: پنل مانیتورینگ ۳۶۰ درجه و مالی وین دایرکت در Support (دسترسی TopManagerRequiredMixin)."""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from product.direct.automations.models import (
    Automation,
    AutomationExecution,
    IncomingComment,
    IncomingDirectMessage,
)
from product.direct.connections.models import InstagramConnection
from product.direct.subscriptions.models import (
    SubscriptionAccount,
    SubscriptionOffer,
    SubscriptionOrder,
    SubscriptionPlan,
    UserSubscription,
)


class Phase8WindirectSupportPanelTest(TestCase):
    """بررسی دسترسی محدود به CEO/Developer و رندر کامل هر ۵ صفحه مانیتورینگ و مالی وین دایرکت."""

    def setUp(self):
        from core.models import Platform

        Platform.objects.filter(logo="").update(logo="platforms/test.png")
        User = get_user_model()
        self.normal_user = User.objects.create_user(
            phone_number="09120001001",
            password="pass-123",
        )
        self.ceo = User.objects.create_user(
            phone_number="09120001002",
            password="pass-123",
            role=CustomUser.Role.CEO,
            is_staff=True,
        )

        plan = SubscriptionPlan.objects.create(
            name="پرو سازمانی",
            code="pro-sup-p8",
            level=2,
            max_pages=5,
            smart_comments=True,
            smart_direct=True,
            showcases=True,
            forms=True,
        )
        offer = SubscriptionOffer.objects.create(
            plan=plan,
            duration_days=SubscriptionOffer.Duration.MONTH,
            price=890000,
        )
        now = timezone.now()
        acc = SubscriptionAccount.objects.create(user=self.normal_user)
        UserSubscription.objects.create(
            account=acc,
            offer=offer,
            kind=UserSubscription.Kind.PAID,
            plan_name=plan.name,
            duration_days=offer.duration_days,
            capabilities=plan.capabilities(),
            starts_at=now - timedelta(days=2),
            ends_at=now + timedelta(days=28),
        )
        SubscriptionOrder.objects.create(
            user=self.normal_user,
            offer=offer,
            status=SubscriptionOrder.Status.PAID,
            quote={"base": 890000, "discount": 90000, "net": 800000, "vat": 80000, "total": 880000},
            settled_at=now,
        )

        conn = InstagramConnection.objects.create(
            owner=self.normal_user,
            username="monitored_shop",
            instagram_user_id="uuid-mon-p8",
            status=InstagramConnection.Status.CONNECTED,
        )
        rule = Automation.objects.create(
            connection=conn,
            name="قانون مانیتورینگ",
            target_type=Automation.TargetType.POST,
            match_type=Automation.MatchType.CONTAINS,
            reply_channel=Automation.ReplyChannel.DIRECT,
        )
        ev = IncomingComment.objects.create(
            connection=conn,
            external_comment_id="c_mon_1",
            media_id="m_mon_1",
            text="قیمت؟",
            customer_id="cust_mon_1",
            customer_username="viewer1",
        )
        AutomationExecution.objects.create(
            automation=rule,
            event=ev,
            status=AutomationExecution.Status.FAILED,
            response_payload={"error": "rate_limit"},
        )
        IncomingDirectMessage.objects.create(
            connection=conn,
            external_message_id="dm_mon_1",
            sender_id="ig_mon_1",
            text="سلام",
            response={"automation_name": "پاسخ دایرکت", "ok": True},
        )

    def test_normal_user_cannot_access_windirect_support_pages(self):
        self.client.force_login(self.normal_user)
        for name in (
            "support:windirect_dashboard",
            "support:windirect_finance",
            "support:windirect_pages",
            "support:windirect_executions",
            "support:windirect_subscriptions",
        ):
            resp = self.client.get(reverse(name))
            self.assertIn(resp.status_code, (302, 403), name)

    def test_ceo_can_view_all_five_windirect_support_pages(self):
        self.client.force_login(self.ceo)

        r_dash = self.client.get(reverse("support:windirect_dashboard"))
        self.assertEqual(r_dash.status_code, 200)
        self.assertContains(r_dash, "مانیتورینگ جامع وین دایرکت")
        self.assertContains(r_dash, "@monitored_shop")

        r_fin = self.client.get(reverse("support:windirect_finance"))
        self.assertEqual(r_fin.status_code, 200)
        self.assertContains(r_fin, "پرو سازمانی")
        self.assertContains(r_fin, "880,000")

        r_pages = self.client.get(reverse("support:windirect_pages"))
        self.assertEqual(r_pages.status_code, 200)
        self.assertContains(r_pages, "@monitored_shop")

        r_exec = self.client.get(reverse("support:windirect_executions"), {"status": "failed"})
        self.assertEqual(r_exec.status_code, 200)
        self.assertContains(r_exec, "قانون مانیتورینگ")

        r_subs = self.client.get(reverse("support:windirect_subscriptions"))
        self.assertEqual(r_subs.status_code, 200)
        self.assertContains(r_subs, "09120001001")
