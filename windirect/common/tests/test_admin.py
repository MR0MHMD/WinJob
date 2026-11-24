"""تست‌های خودکار استاندارد پنل ادمین در همهٔ اپ‌های وین دایرکت."""

from datetime import timedelta

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.messages.storage.fallback import FallbackStorage
from django.test import RequestFactory, TestCase
from django.utils import timezone

from windirect.comments.models import MediaUpload
from windirect.subscriptions.models import (
    SubscriptionAccount,
    SubscriptionOffer,
    SubscriptionPlan,
    UserSubscription,
    WindirectCoupon,
)
from windirect.subscriptions.services import as_datetime


WINDIRECT_APP_LABELS = {
    "connections",
    "comments",
    "direct",
    "showcases",
    "forms",
    "subscriptions",
}


class WindirectAdminStandardsTest(TestCase):
    """بررسی یکپارچگی دسترسی‌ها، ثبت مدل‌ها و ستون اول id در ادمین وین دایرکت."""

    def setUp(self):
        User = get_user_model()
        self.superuser = User.objects.create_superuser(
            phone_number="09120000099",
            password="test-password-123",
        )
        self.factory = RequestFactory()

    def _make_admin_request(self):
        request = self.factory.get("/admin/")
        request.user = self.superuser
        request.session = {}
        request._messages = FallbackStorage(request)
        return request

    def test_all_windirect_admins_start_list_display_with_id(self):
        """اولین ستون list_display در تمام ادمین‌های وین دایرکت باید id باشد."""
        checked = 0
        for model, model_admin in admin.site._registry.items():
            if model._meta.app_label not in WINDIRECT_APP_LABELS:
                continue
            checked += 1
            list_display = model_admin.get_list_display(self._make_admin_request())
            self.assertGreater(len(list_display), 0, f"{model.__name__} list_display خالی است.")
            self.assertEqual(
                list_display[0],
                "id",
                f"اولین ستون list_display در {model_admin.__class__.__name__} باید 'id' باشد (فعلی: {list_display[0]}).",
            )
        self.assertGreaterEqual(checked, 19)

    def test_superuser_has_full_crud_permissions_on_all_windirect_admins(self):
        """سوپریوزر باید در همهٔ مدل‌های وین دایرکت امکان افزودن، ویرایش و حذف داشته باشد."""
        request = self._make_admin_request()
        for model, model_admin in admin.site._registry.items():
            if model._meta.app_label not in WINDIRECT_APP_LABELS:
                continue
            self.assertTrue(
                model_admin.has_add_permission(request),
                f"{model_admin.__class__.__name__} امکان افزودن را بسته است.",
            )
            self.assertTrue(
                model_admin.has_change_permission(request),
                f"{model_admin.__class__.__name__} امکان ویرایش را بسته است.",
            )
            self.assertTrue(
                model_admin.has_delete_permission(request),
                f"{model_admin.__class__.__name__} امکان حذف را بسته است.",
            )

    def test_missing_models_are_registered(self):
        """مدل‌های WindirectCoupon و MediaUpload باید در پنل ادمین ثبت شده باشند."""
        self.assertIn(WindirectCoupon, admin.site._registry)
        self.assertIn(MediaUpload, admin.site._registry)

    def test_subscription_admin_actions_reset_trial_and_extend_30_days(self):
        """اکشن‌های ریست دوره رایگان و تمدید ۳۰ روزه باید بدون خطا اجرا شوند."""
        plan = SubscriptionPlan.objects.create(
            name="رایگان تست",
            code="free-test-admin",
            level=1,
            is_trial=True,
            max_pages=1,
        )
        offer = SubscriptionOffer.objects.create(
            plan=plan,
            duration_days=SubscriptionOffer.Duration.MONTHLY,
            price=0,
        )
        now = timezone.now()
        account = SubscriptionAccount.objects.create(
            user=self.superuser,
            trial_used_at=now - timedelta(days=10),
        )
        sub = UserSubscription.objects.create(
            account=account,
            offer=offer,
            kind=UserSubscription.Kind.TRIAL,
            plan_name=plan.name,
            plan_level=plan.level,
            capabilities={"max_pages": 1, "smart_comments": True},
            starts_at=now - timedelta(days=10),
            ends_at=now - timedelta(days=1),
        )

        # ۱. تست تمدید ۳۰ روزه
        sub_admin = admin.site._registry[UserSubscription]
        sub_admin.action_extend_30_days(
            self._make_admin_request(),
            UserSubscription.objects.filter(pk=sub.pk),
        )
        sub.refresh_from_db()
        self.assertGreater(as_datetime(sub.ends_at), now + timedelta(days=28))

        # ۲. تست ریست دوره رایگان
        acc_admin = admin.site._registry[SubscriptionAccount]
        acc_admin.action_reset_trial(
            self._make_admin_request(),
            SubscriptionAccount.objects.filter(pk=account.pk),
        )
        account.refresh_from_db()
        self.assertIsNone(account.trial_used_at)
        self.assertFalse(UserSubscription.objects.filter(pk=sub.pk).exists())
