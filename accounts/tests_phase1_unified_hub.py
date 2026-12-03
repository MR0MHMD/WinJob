"""تست‌های فاز ۱ ریفکتور سوپرپلتفرم وینجاب: ثبت‌نام ساده، ریدایرکت next، میز کار مرکزی، فعال‌سازی در لحظه و دسترسی برداشت وجه."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.forms import RegistrationForm
from accounts.services.registration_service import RegistrationService
from product.direct.subscriptions.models import ReferralCode


class Phase1UnifiedHubAndAuthTests(TestCase):
    def setUp(self):
        from core.models import Platform
        Platform.objects.filter(logo="").update(logo="platforms/test.png")

        User = get_user_model()
        self.basic_user = User.objects.create_user(
            phone_number="09121112201",
            password="Password123!",
            nickname="کاربر تست",
        )
        self.ceo_user = User.objects.create_user(
            phone_number="09121112202",
            password="Password123!",
            nickname="مدیرعامل",
            role="ceo",
        )
        self.affiliate_user = User.objects.create_user(
            phone_number="09121112203",
            password="Password123!",
            nickname="شریک تجاری",
        )
        ReferralCode.objects.create(
            owner=self.affiliate_user,
            code="PHASE1_PARTNER",
            role=ReferralCode.Role.PARTNER,
            is_active=True,
        )

    def test_registration_form_requires_no_legacy_role(self):
        form = RegistrationForm(
            data={
                "phone_number": "09129998877",
                "nickname": "علی رضایی",
                "password": "Password123!",
                "password_confirm": "Password123!",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertNotIn("role", form.fields)

    def test_login_respects_next_and_defaults_to_workspace_hub(self):
        # 1. With valid ?next=
        res = self.client.post(
            reverse("accounts:login") + "?next=/direct/plans/",
            {"phone_number": "09121112201", "password": "Password123!", "next": "/direct/plans/"},
        )
        self.assertRedirects(res, "/direct/plans/", fetch_redirect_response=False)
        self.client.logout()

        # 2. Without ?next= -> Unified Workspace Hub
        res2 = self.client.post(
            reverse("accounts:login"),
            {"phone_number": "09121112201", "password": "Password123!"},
        )
        self.assertRedirects(res2, reverse("accounts:dashboard_router"), fetch_redirect_response=False)
        self.client.logout()

        # 3. External unsafe ?next= blocked -> falls back to Workspace Hub
        res3 = self.client.post(
            reverse("accounts:login"),
            {"phone_number": "09121112201", "password": "Password123!", "next": "https://evil.example/phish"},
        )
        self.assertRedirects(res3, reverse("accounts:dashboard_router"), fetch_redirect_response=False)

    def test_workspace_hub_renders_and_on_demand_activation(self):
        self.client.force_login(self.basic_user)
        hub_res = self.client.get(reverse("accounts:dashboard_router"))
        self.assertEqual(hub_res.status_code, 200)
        self.assertContains(hub_res, "وین دایرکت")
        self.assertContains(hub_res, "وین فوروارد")
        self.assertContains(hub_res, "وین ادز")
        self.assertContains(hub_res, "وین مدیا")

        # Activate WinAds Advertiser On-Demand
        act_res = self.client.post(
            reverse("accounts:activate_service_role"),
            {"service_role": "advertiser"},
        )
        self.assertRedirects(act_res, reverse("advertisers:dashboard"), fetch_redirect_response=False)
        self.basic_user.refresh_from_db()
        self.assertTrue(self.basic_user.is_advertiser)

    def test_withdrawal_eligibility_matrix(self):
        # Basic user & Advertiser -> NOT allowed to withdraw
        self.assertFalse(self.basic_user.can_withdraw_wallet)
        RegistrationService.activate_advertiser_profile(self.basic_user)
        self.basic_user.refresh_from_db()
        self.assertFalse(self.basic_user.can_withdraw_wallet)

        # Management (CEO) -> allowed
        self.assertTrue(self.ceo_user.can_withdraw_wallet)

        # WinDirect Affiliate Partner -> allowed
        self.assertTrue(self.affiliate_user.can_withdraw_wallet)

        # Influencer -> allowed
        RegistrationService.activate_influencer_profile(self.basic_user)
        self.basic_user.refresh_from_db()
        self.assertTrue(self.basic_user.can_withdraw_wallet)
