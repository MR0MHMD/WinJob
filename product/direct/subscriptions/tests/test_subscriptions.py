"""تست‌های جامع نسخه ۲ اشتراک‌های وین دایرکت: نرخ‌گذاری فالوورمحور، سبد پویا، کد معرف ۳ سطحی، تسهیم ۵ حالته و پنل بازاریابی."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from payment.models import Wallet
from payment.services.commission import calculate_subscription_breakdown
from payment.services.create_invoice import create_subscription_invoice
from payment.services.subscription_payment import pay_subscription_wallet
from product.direct.common.webhooks.system import handle_get_profile
from product.direct.connections.models import InstagramConnection
from product.direct.subscriptions.access import require_connection
from product.direct.subscriptions.models import (
    AffiliateCommission,
    ReferralCode,
    SubscriptionOffer,
    SubscriptionOrder,
    SubscriptionPlan,
    UserSubscription,
)
from product.direct.subscriptions.services import (
    account_for,
    calculate_bundle_price,
    create_bundle_order,
    remaining_periods,
)


class SubscriptionsV2DomainTest(TestCase):
    """بررسی کامل قیمت‌گذاری فالوورمحور، جریمه ۲۰ هزاری، تسهیم ۵ حالته، تمدید مادام‌العمر و محرمانگی بازاریابی."""

    def setUp(self):
        from core.models import Platform

        Platform.objects.filter(logo="").update(logo="platforms/test.png")
        User = get_user_model()
        self.ceo = User.objects.create_user(phone_number="09120001001", password="p", role="ceo")
        self.dev = User.objects.create_user(phone_number="09120001002", password="p", role="developer")
        self.partner = User.objects.create_user(phone_number="09120001003", password="p")
        self.marketer = User.objects.create_user(phone_number="09120001004", password="p")
        self.marketer2 = User.objects.create_user(phone_number="09120001005", password="p")
        self.user = User.objects.create_user(phone_number="09120005501", password="pass-123")
        self.user2 = User.objects.create_user(phone_number="09120005502", password="pass-123")
        self.user3 = User.objects.create_user(phone_number="09120005503", password="pass-123")

        self.partner_ref = ReferralCode.objects.create(
            owner=self.partner,
            code="PARTNER1",
            role=ReferralCode.Role.PARTNER,
            is_active=True,
        )
        self.marketer_ref = ReferralCode.objects.create(
            owner=self.marketer,
            code="MKT1",
            role=ReferralCode.Role.MARKETER,
            parent_partner=self.partner,
            is_active=True,
        )
        self.marketer2_ref = ReferralCode.objects.create(
            owner=self.marketer2,
            code="MKT2",
            role=ReferralCode.Role.MARKETER,
            parent_partner=self.partner,
            is_active=True,
        )

        self.trial_plan = SubscriptionPlan.objects.filter(is_trial=True).first()
        if not self.trial_plan:
            self.trial_plan = SubscriptionPlan.objects.create(
                name="تست رایگان",
                code="trial-v2-t",
                level=1,
                is_trial=True,
                max_pages=1,
            )
        self.trial_offer, _ = SubscriptionOffer.objects.get_or_create(
            plan=self.trial_plan,
            duration_days=7,
            defaults={"price": 0, "is_active": True},
        )
        self.conn = InstagramConnection.objects.create(
            owner=self.user,
            username="sub_shop",
            instagram_user_id="ig-sub-01",
            status=InstagramConnection.Status.CONNECTED,
        )
        self.client.force_login(self.user)

    def _fund_wallet(self, user, amount=50_000_000):
        w, _ = Wallet.objects.get_or_create(user=user)
        w.balance = amount
        w.save(update_fields=["balance"])
        return w

    def test_bundle_pricing_exact_formula(self):
        # ۱ اقتصادی ماهانه = 499,000 (100%)
        self.assertEqual(calculate_bundle_price(1, 0, 30)["final_price"], 499000)
        # ۲ اقتصادی ماهانه = 499,000 * (1 + 0.80) = 898,200
        self.assertEqual(calculate_bundle_price(2, 0, 30)["final_price"], 898200)
        # ۳ اقتصادی ماهانه = 499,000 * (1 + 0.80 + 0.65) = 1,222,550
        self.assertEqual(calculate_bundle_price(3, 0, 30)["final_price"], 1222550)
        # ۴ اقتصادی ماهانه = 499,000 * (1 + 0.80 + 0.65 + 0.50) = 1,472,050
        q4 = calculate_bundle_price(4, 0, 30)
        self.assertEqual(q4["final_price"], 1472050)
        self.assertEqual(q4["economy_gross"], 1996000)
        self.assertEqual(q4["economy_discount"], 523950)
        # ۳ حرفه‌ای ماهانه = 1,390,000 * (1 + 0.80 + 0.65) = 3,405,500
        self.assertEqual(calculate_bundle_price(0, 3, 30)["final_price"], 3405500)
        # ۲ اقتصادی + ۱ حرفه‌ای ماهانه = 898,200 + 1,390,000 = 2,288,200
        self.assertEqual(calculate_bundle_price(2, 1, 30)["final_price"], 2288200)
        # سه‌ماهه ۷٪ تخفیف: 499,000 * 3 * 0.93 = 1,392,210
        self.assertEqual(calculate_bundle_price(1, 0, 90)["final_price"], 1392210)
        # سالانه ۱۰٪ تخفیف: 499,000 * 12 * 0.90 = 5,389,200
        self.assertEqual(calculate_bundle_price(1, 0, 365)["final_price"], 5389200)

    def test_plans_and_subscription_pages_render_without_installments(self):
        resp = self.client.get(reverse("direct:plans"))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "اقساط")
        self.assertEqual(self.client.get(reverse("direct:subscription")).status_code, 200)

    def test_trial_activates_once_for_7_days(self):
        with self.assertRaises(ValidationError):
            require_connection(self.conn, "forms")

        url = reverse("direct:trial_activate", kwargs={"pk": self.trial_offer.pk})
        self.assertEqual(self.client.post(url).status_code, 302)
        sub = UserSubscription.objects.filter(account__user=self.user).first()
        self.assertIsNotNone(sub)
        self.assertEqual(sub.duration_days, 7)
        require_connection(self.conn, "forms")

    def test_follower_mismatch_enforcement_and_20k_penalty(self):
        self._fund_wallet(self.user)
        # کاربر فقط ۱ پیج اقتصادی (تا ۳۰٬۰۰۰) می‌خرد
        order = create_bundle_order(self.user, economy_pages=1, pro_pages=0, duration_days=30)
        create_subscription_invoice(order)
        pay_subscription_wallet(order, self.user)

        # پیج با دقیقاً ۳۰٬۰۰۰ فالوور → اقتصادی است و مجاز!
        self.conn.followers_synced_at = None
        self.conn.save(update_fields=["followers_synced_at"])
        with patch("product.direct.common.boxapi.delete_account", return_value=True) as mock_del:
            handle_get_profile({"account_id": "ig-sub-01", "data": {"result": {"followers_count": 30000}}})
            mock_del.assert_not_called()
        self.conn.refresh_from_db()
        self.assertEqual(self.conn.status, InstagramConnection.Status.CONNECTED)
        self.assertEqual(self.conn.follower_tier, InstagramConnection.FollowerTier.ECONOMY)

        # پیج دوم با ۳۰٬۰۰۱ فالوور (حرفه‌ای) بدون ظرفیت حرفه‌ای → حذف از BoxAPI و ثبت جریمه ۲۰٬۰۰۰ تومانی
        conn2 = InstagramConnection.objects.create(
            owner=self.user,
            username="big_page",
            instagram_user_id="ig-big-02",
            status=InstagramConnection.Status.CONNECTED,
        )
        with patch("product.direct.common.boxapi.delete_account", return_value=True) as mock_del:
            handle_get_profile({"account_id": "ig-big-02", "data": {"result": {"followers_count": 30001}}})
            mock_del.assert_called_once_with("ig-big-02")
        conn2.refresh_from_db()
        self.assertEqual(conn2.status, InstagramConnection.Status.DISCONNECTED)
        acc = account_for(self.user)
        self.assertEqual(acc.pending_mismatch_penalty, 20000)

        # هنگام ارتقا به ظرفیت حرفه‌ای، جریمه ۲۰٬۰۰۰ تومانی خودکار روی سفارش اعمال می‌شود
        up_order = create_bundle_order(
            self.user, economy_pages=1, pro_pages=1, duration_days=30, kind="upgrade"
        )
        self.assertEqual(up_order.quote["mismatch_penalty"], 20000)

    def test_five_commission_scenarios_lifetime_renewal_and_one_gen_cap(self):
        self._fund_wallet(self.user)
        self._fund_wallet(self.user2)
        self._fund_wallet(self.user3)

        # سناریو ۴: خرید user1 با کد بازاریاب زیرمجموعه (MKT1) → 30% marketer / 20% partner / 25% ceo / 25% dev + 3 روز هدیه
        o1 = create_bundle_order(
            self.user, economy_pages=1, pro_pages=0, duration_days=30, referral_code="MKT1"
        )
        inv1 = create_subscription_invoice(o1)
        pay_subscription_wallet(o1, self.user)

        c1 = AffiliateCommission.objects.get(order=o1)
        self.assertEqual(c1.scenario, AffiliateCommission.Scenario.MARKETER_SUB)
        self.assertTrue(c1.paid_out)
        self.assertEqual(c1.partner_user_id, self.partner.pk)
        self.assertEqual(c1.marketer_user_id, self.marketer.pk)
        self.assertEqual(c1.marketer_amount, c1.net_profit * 30 // 100)
        self.assertEqual(c1.partner_amount, c1.net_profit * 20 // 100)
        # بررسی هدیه ۳ روزه خریدار + ساخت خودکار کد معرف مشتری
        self.assertEqual(len(remaining_periods(account_for(self.user))), 2)
        u1_ref = ReferralCode.objects.get(owner=self.user)
        self.assertEqual(u1_ref.role, ReferralCode.Role.CUSTOMER)

        # استفاده مجدد از همان کد MKT1 توسط همان کاربر باید رد شود
        with self.assertRaises(ValidationError):
            create_bundle_order(
                self.user, economy_pages=1, pro_pages=0, duration_days=30, referral_code="MKT1"
            )

        # تمدید مادام‌العمر user1 بدون کد معرف → ۲۰٪ به شریک تجاری، ۴۰/۴۰ مدیرعامل/توسعه‌دهنده
        o_ren = create_bundle_order(self.user, economy_pages=1, pro_pages=0, duration_days=30)
        create_subscription_invoice(o_ren)
        pay_subscription_wallet(o_ren, self.user)
        c_ren = AffiliateCommission.objects.get(order=o_ren)
        self.assertEqual(c_ren.scenario, AffiliateCommission.Scenario.LIFETIME_RENEWAL)
        self.assertEqual(c_ren.partner_user_id, self.partner.pk)
        self.assertEqual(c_ren.partner_amount, c_ren.net_profit * 20 // 100)

        # سناریو ۵ (نسل ۱): user2 با کد معرف مشتری user1 خرید می‌کند → ۲۰٪ به شریک تجاری + ۳ روز هدیه برای هر دو
        o2 = create_bundle_order(
            self.user2, economy_pages=1, pro_pages=0, duration_days=30, referral_code=u1_ref.code
        )
        create_subscription_invoice(o2)
        pay_subscription_wallet(o2, self.user2)
        c2 = AffiliateCommission.objects.get(order=o2)
        self.assertEqual(c2.scenario, AffiliateCommission.Scenario.CUSTOMER_FROM_NETWORK)
        self.assertEqual(c2.partner_user_id, self.partner.pk)
        self.assertEqual(c2.partner_amount, c2.net_profit * 20 // 100)

        # کنترل محدودیت ۱ نسل: user3 با کد معرف user2 خرید می‌کند → باید ارگانیک (۵۰/۵۰ بدون سهم شریک) باشد!
        u2_ref = ReferralCode.objects.get(owner=self.user2)
        o3 = create_bundle_order(
            self.user3, economy_pages=1, pro_pages=0, duration_days=30, referral_code=u2_ref.code
        )
        create_subscription_invoice(o3)
        pay_subscription_wallet(o3, self.user3)
        c3 = AffiliateCommission.objects.get(order=o3)
        self.assertEqual(c3.scenario, AffiliateCommission.Scenario.CUSTOMER_ORGANIC)
        self.assertEqual(c3.partner_amount, 0)

    def test_affiliate_dashboard_strict_privacy_isolation(self):
        self._fund_wallet(self.user)
        o1 = create_bundle_order(
            self.user, economy_pages=1, pro_pages=0, duration_days=30, referral_code="MKT1"
        )
        create_subscription_invoice(o1)
        pay_subscription_wallet(o1, self.user)

        # بازاریاب ۲ (همکار) نباید هیچ اطلاعاتی از فروش بازاریاب ۱ یا شریک ببیند
        self.client.force_login(self.marketer2)
        r_m2 = self.client.get(reverse("direct:affiliate_dashboard"))
        self.assertEqual(r_m2.status_code, 200)
        self.assertNotContains(r_m2, "MKT1")
        self.assertEqual(r_m2.context["total_sales"], 0)
        c_m2 = self.client.get(reverse("direct:affiliate_chart_api")).json()
        self.assertEqual(c_m2["role"], "marketer")
        self.assertNotIn("marketer_labels", c_m2)

        # شریک تجاری باید هم فروش و هم تیم خودش را ببیند
        self.client.force_login(self.partner)
        r_p = self.client.get(reverse("direct:affiliate_dashboard"))
        self.assertEqual(r_p.status_code, 200)
        self.assertContains(r_p, "MKT1")
        self.assertEqual(r_p.context["total_sales"], 1)
        c_p = self.client.get(reverse("direct:affiliate_chart_api")).json()
        self.assertEqual(c_p["role"], "partner")
        self.assertIn("scenario_labels", c_p)
