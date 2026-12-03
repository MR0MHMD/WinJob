"""تست‌های جامع زیرساخت مشترک وین دایرکت: داشبورد، کش و صف دایرکت، امنیت وبهوک، ادمین و سلامت قالب‌ها."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from product.direct.common.cache_store import (
    clear_dm_sequence_queue,
    clear_form_draft,
    get_form_draft,
    pop_next_dm_sequence_step,
    set_dm_sequence_queue,
    set_form_draft,
)
from product.direct.common.webhooks.security import verify_boxapi_signature
from product.direct.connections.models import InstagramConnection
from product.direct.subscriptions.models import (
    SubscriptionAccount,
    SubscriptionOffer,
    SubscriptionPlan,
    UserSubscription,
)


class WindirectCommonInfraTest(TestCase):
    """بررسی داشبورد، API نمودار، کش اشتراکی، امنیت وبهوک، ادمین جنگو و بهداشت کامل قالب‌ها."""

    def setUp(self):
        from core.models import Platform

        Platform.objects.filter(logo="").update(logo="platforms/test.png")
        User = get_user_model()
        self.user = User.objects.create_user(phone_number="09120001101", password="pass-123")
        self.admin_user = User.objects.create_superuser(
            phone_number="09120001199", password="admin-pass-123"
        )
        self.conn = InstagramConnection.objects.create(
            owner=self.user,
            username="wd_common_shop",
            instagram_user_id="ig-common-01",
            status=InstagramConnection.Status.CONNECTED,
        )
        plan = SubscriptionPlan.objects.create(
            name="پرو مشترک",
            code="pro-common-t",
            level=2,
            max_pages=3,
            smart_comments=True,
            smart_direct=True,
            showcases=True,
            forms=True,
        )
        offer = SubscriptionOffer.objects.create(
            plan=plan, duration_days=SubscriptionOffer.Duration.MONTH, price=490000
        )
        now = timezone.now()
        acc = SubscriptionAccount.objects.create(user=self.user)
        UserSubscription.objects.create(
            account=acc,
            offer=offer,
            kind=UserSubscription.Kind.PAID,
            plan_name=plan.name,
            duration_days=offer.duration_days,
            capabilities=plan.capabilities(),
            starts_at=now - timedelta(days=1),
            ends_at=now + timedelta(days=29),
        )

    def test_dashboard_and_chart_api_ranges(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("direct:dashboard"))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertIn("wd-shell", html)
        self.assertIn("سایر خدمات وینجاب", html)

        for rng in ("24h", "7d", "14d", "30d"):
            r_api = self.client.get(reverse("direct:dashboard_chart_api") + f"?range={rng}")
            self.assertEqual(r_api.status_code, 200)
            data = json.loads(r_api.content.decode("utf-8"))
            self.assertIn("labels", data)
            self.assertIn("post", data)
            self.assertIn("story", data)
            self.assertIn("direct", data)
            self.assertIn("summary", data)

    def test_cache_store_dm_sequence_and_form_draft(self):
        clear_dm_sequence_queue("acc_1", "u_1")
        set_dm_sequence_queue(
            "acc_1",
            "u_1",
            [{"kind": "text", "text": "پیام ۲"}, {"kind": "text", "text": "پیام ۳"}],
        )
        step1 = pop_next_dm_sequence_step("acc_1", "u_1")
        step2 = pop_next_dm_sequence_step("acc_1", "u_1")
        step3 = pop_next_dm_sequence_step("acc_1", "u_1")
        self.assertEqual(step1["text"], "پیام ۲")
        self.assertEqual(step2["text"], "پیام ۳")
        self.assertIsNone(step3)

        clear_form_draft(self.conn.pk, "u_draft")
        set_form_draft(self.conn.pk, "u_draft", {"form_id": 1, "answers": ["علی"]}, timeout=120)
        self.assertEqual(get_form_draft(self.conn.pk, "u_draft")["answers"], ["علی"])
        clear_form_draft(self.conn.pk, "u_draft")
        self.assertIsNone(get_form_draft(self.conn.pk, "u_draft"))

    def test_webhook_hmac_signature_verification(self):
        secret = "test-secret-key"
        ts = "1700000000"
        body = b'{"event_type":"messaging","account_id":"ig-common-01"}'
        signed = f"{ts}.".encode("utf-8") + body
        digest = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
        ok, reason = verify_boxapi_signature(body, f"sha256={digest}", ts, secret, now=1700000010)
        self.assertTrue(ok, reason)
        ok_bad, _ = verify_boxapi_signature(body, "sha256=invalid", ts, secret, now=1700000010)
        self.assertFalse(ok_bad)
        ok_replay, reason_r = verify_boxapi_signature(body, f"sha256={digest}", ts, secret, now=1700009999)
        self.assertFalse(ok_replay)
        self.assertEqual(reason_r, "timestamp_out_of_window")

    def test_all_windirect_admin_changelists_render_200(self):
        self.client.force_login(self.admin_user)
        admin_urls = [
            "admin:connections_instagramconnection_changelist",
            "admin:automations_automation_changelist",
            "admin:automations_automationresponseitem_changelist",
            "admin:automations_automationkeyword_changelist",
            "admin:automations_commentreplytemplate_changelist",
            "admin:automations_incomingcomment_changelist",
            "admin:automations_incomingdirectmessage_changelist",
            "admin:automations_automationexecution_changelist",
            "admin:automations_mediaupload_changelist",
            "admin:tools_showcase_changelist",
            "admin:tools_conversationform_changelist",
            "admin:tools_formsubmission_changelist",
            "admin:subscriptions_subscriptionplan_changelist",
            "admin:subscriptions_subscriptionoffer_changelist",
            "admin:subscriptions_subscriptionaccount_changelist",
            "admin:subscriptions_subscriptionorder_changelist",
            "admin:subscriptions_usersubscription_changelist",
            "admin:subscriptions_windirectcoupon_changelist",
        ]
        for url_name in admin_urls:
            resp = self.client.get(reverse(url_name))
            self.assertEqual(resp.status_code, 200, f"Admin failed: {url_name}")

    def test_all_windirect_templates_hygiene_and_custom_base(self):
        base_dir = Path(settings.BASE_DIR) / "templates" / "product" / "direct"
        base_file = base_dir / "base.html"
        self.assertTrue(base_file.exists())
        self.assertIn('{% extends "parent/base.html" %}', base_file.read_text(encoding="utf-8"))

        for html_file in sorted(base_dir.rglob("*.html")):
            rel = html_file.relative_to(base_dir).as_posix()
            content = html_file.read_text(encoding="utf-8")
            self.assertNotIn("<style", content.lower(), rel)
            self.assertNotIn("style=", content.lower(), rel)
            self.assertNotIn("fi-", content, rel)
            self.assertNotIn("boxapi", content.lower(), rel)
            self.assertNotIn("apibox", content.lower(), rel)
            if not rel.startswith("partials/") and rel != "base.html":
                self.assertIn('{% extends "product/direct/base.html" %}', content, rel)
                self.assertIn("wd-shell", content, rel)

    def test_all_windirect_urls_follow_clean_prefix(self):
        expected = {
            reverse("direct:dashboard"): "/direct/",
            reverse("direct:dashboard_chart_api"): "/direct/api/dashboard/chart/",
            reverse("direct:instagram_webhook"): "/direct/webhooks/instagram/",
            reverse("direct:connections"): "/direct/pages/",
            reverse("direct:instagram_connect"): "/direct/pages/connect/",
            reverse("direct:instagram_callback"): "/direct/pages/callback/",
            reverse("direct:rules"): "/direct/automations/",
            reverse("direct:logs"): "/direct/logs/",
            reverse("direct:upload_media"): "/direct/api/media/upload/",
            reverse("direct:asset_list", kwargs={"kind": "showcases"}): "/direct/showcases/",
            reverse("direct:asset_list", kwargs={"kind": "forms"}): "/direct/forms/",
            reverse("direct:plans"): "/direct/plans/",
            reverse("direct:subscription"): "/direct/subscription/",
        }
        for actual, want in expected.items():
            self.assertTrue(actual.startswith("/direct/"), actual)
            self.assertEqual(actual, want)


class BoxapiOpsAndAutoScaleTest(TestCase):
    """تست پاک‌سازی فایل‌های فضای ابری، فایل‌های یتیم ادمین و مقیاس‌دهی خودکار سقف پیج."""

    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        self.admin = User.objects.create_superuser(
            phone_number="09120009911",
            password="admin-pass-123",
        )
        self.client.force_login(self.admin)

    def test_orphan_media_cleanup_respects_grace_window_and_admin_endpoint(self):
        from datetime import timedelta
        from unittest.mock import patch
        from django.utils import timezone
        from product.direct.automations.models import MediaUpload
        from product.direct.automations.services_media import cleanup_orphan_media_uploads

        now = timezone.now()
        old_pending = MediaUpload.objects.create(
            boxapi_file_id="uuid-old-pending",
            boxapi_url="https://cdn.example.com/old.jpg",
            file_name="old.jpg",
            file_size=1024 * 1024,
            file_kind="image",
            status=MediaUpload.Status.PENDING,
        )
        MediaUpload.objects.filter(pk=old_pending.pk).update(created_at=now - timedelta(minutes=45))

        fresh_pending = MediaUpload.objects.create(
            boxapi_file_id="uuid-fresh-pending",
            boxapi_url="https://cdn.example.com/fresh.jpg",
            file_name="fresh.jpg",
            file_size=512 * 1024,
            file_kind="image",
            status=MediaUpload.Status.PENDING,
        )
        orphan = MediaUpload.objects.create(
            boxapi_file_id="uuid-orphan",
            boxapi_url="https://cdn.example.com/orphan.pdf",
            file_name="orphan.pdf",
            file_size=2 * 1024 * 1024,
            file_kind="file",
            status=MediaUpload.Status.ORPHAN,
        )
        attached = MediaUpload.objects.create(
            boxapi_file_id="uuid-attached",
            boxapi_url="https://cdn.example.com/attached.jpg",
            file_name="attached.jpg",
            file_size=1024,
            file_kind="image",
            status=MediaUpload.Status.ATTACHED,
        )

        with patch("product.direct.common.boxapi.delete_file", return_value=True) as mock_del:
            res = cleanup_orphan_media_uploads(grace_minutes=30)

        self.assertEqual(res["deleted"], 2)
        self.assertEqual(res["failed"], 0)
        self.assertEqual(mock_del.call_count, 2)
        self.assertFalse(MediaUpload.objects.filter(pk=old_pending.pk).exists())
        self.assertFalse(MediaUpload.objects.filter(pk=orphan.pk).exists())
        self.assertTrue(MediaUpload.objects.filter(pk=fresh_pending.pk).exists())
        self.assertTrue(MediaUpload.objects.filter(pk=attached.pk).exists())

        # تست اندپوینت دکمه ادمین
        with patch("product.direct.common.boxapi.delete_file", return_value=True):
            resp = self.client.post(reverse("admin:automations_mediaupload_cleanup_orphans"))
        self.assertEqual(resp.status_code, 302)

    def test_cleanup_boxapi_files_command_and_page_limit_autoscale(self):
        from io import StringIO
        from unittest.mock import patch
        from django.core.management import call_command
        from django.test import override_settings
        from product.direct.automations.models import MediaUpload
        from product.direct.common import boxapi

        MediaUpload.objects.create(
            boxapi_file_id="remote-1",
            boxapi_url="https://cdn.example.com/r1.jpg",
            file_name="r1.jpg",
            file_size=1024,
            file_kind="image",
            status=MediaUpload.Status.ATTACHED,
        )

        with patch("product.direct.common.boxapi.get_storage_usage", return_value={"data": {"used_mb": 12}}),              patch("product.direct.common.boxapi.list_files", return_value={"success": True, "data": [{"id": "remote-1", "name": "r1.jpg"}], "pagination": {"last_page": 1}}),              patch("product.direct.common.boxapi.delete_file", return_value=True) as mock_del:
            out = StringIO()
            call_command("cleanup_boxapi_files", "--all", "--yes", "--sync-db", stdout=out)
            self.assertEqual(mock_del.call_count, 1)
            self.assertFalse(MediaUpload.objects.filter(boxapi_file_id="remote-1").exists())

        # تست بافر روزانه و کاهش شبانه سقف پیج
        with override_settings(BOXAPI_WALLET_TOKEN="tok-test", BOXAPI_AUTO_SCALE_PAGE_LIMIT=True):
            # حالت ۱: جایگاه خالی وجود دارد → افزایش انجام نمی‌شود
            with patch("product.direct.common.boxapi.get_page_limit", return_value={"ok": True, "data": {"page_limit": 5, "pages_used": 3, "daily_unit_price": 5000, "balance": 100000}}),                  patch("product.direct.common.boxapi.change_page_limit") as mock_change:
                slot = boxapi.ensure_page_slot_available()
                self.assertTrue(slot["ok"])
                self.assertFalse(slot["increased"])
                mock_change.assert_not_called()

            # حالت ۲: ظرفیت پر است → ۱ جایگاه اضافه می‌شود
            with patch("product.direct.common.boxapi.get_page_limit", return_value={"ok": True, "data": {"page_limit": 5, "pages_used": 5, "daily_unit_price": 5000, "balance": 100000}}),                  patch("product.direct.common.boxapi.change_page_limit", return_value={"ok": True, "data": {"page_limit": 6, "charged": 5000, "new_balance": 95000}}) as mock_change:
                slot = boxapi.ensure_page_slot_available()
                self.assertTrue(slot["ok"])
                self.assertTrue(slot["increased"])
                mock_change.assert_called_once_with("increase", 1)

            # حالت ۳: همگام‌سازی شبانه ۲ جایگاه خالی را کاهش می‌دهد
            with patch("product.direct.common.boxapi.get_page_limit", return_value={"ok": True, "data": {"page_limit": 6, "pages_used": 4, "daily_unit_price": 5000, "balance": 95000}}),                  patch("product.direct.common.boxapi.change_page_limit", return_value={"ok": True, "data": {"page_limit": 4, "new_balance": 95000}}) as mock_change:
                out = StringIO()
                call_command("sync_boxapi_page_limit", stdout=out)
                mock_change.assert_called_once_with("decrease", 2)

    def test_nightly_maintenance_disconnects_expired_pages_and_syncs_all(self):
        from datetime import timedelta
        from io import StringIO
        from unittest.mock import patch
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.test import override_settings
        from django.utils import timezone
        from product.direct.automations.models import MediaUpload
        from product.direct.connections.models import InstagramConnection

        User = get_user_model()
        expired_user = User.objects.create_user(phone_number="09120008877", password="p123")
        exp_conn = InstagramConnection.objects.create(
            owner=expired_user,
            username="expired_shop",
            instagram_user_id="ig-exp-01",
            status=InstagramConnection.Status.CONNECTED,
        )
        old_file = MediaUpload.objects.create(
            boxapi_file_id="uuid-nightly-1",
            boxapi_url="https://cdn.example.com/n1.jpg",
            file_name="n1.jpg",
            file_size=2048,
            file_kind="image",
            status=MediaUpload.Status.PENDING,
        )
        MediaUpload.objects.filter(pk=old_file.pk).update(created_at=timezone.now() - timedelta(minutes=40))

        with override_settings(BOXAPI_WALLET_TOKEN="tok-nightly"),              patch("product.direct.common.boxapi.delete_account", return_value=True) as mock_del_acc,              patch("product.direct.common.boxapi.get_page_limit", return_value={"ok": True, "data": {"page_limit": 5, "pages_used": 4, "daily_unit_price": 5000, "balance": 100000}}),              patch("product.direct.common.boxapi.change_page_limit", return_value={"ok": True, "data": {"page_limit": 4, "new_balance": 100000}}) as mock_dec,              patch("product.direct.common.boxapi.delete_file", return_value=True) as mock_del_file:
            out = StringIO()
            call_command("windirect_nightly_maintenance", stdout=out)

        exp_conn.refresh_from_db()
        self.assertEqual(exp_conn.status, InstagramConnection.Status.DISCONNECTED)
        mock_del_acc.assert_called_once_with("ig-exp-01")
        mock_dec.assert_called_once_with("decrease", 1)
        mock_del_file.assert_called_once_with("uuid-nightly-1")
        self.assertFalse(MediaUpload.objects.filter(pk=old_file.pk).exists())
