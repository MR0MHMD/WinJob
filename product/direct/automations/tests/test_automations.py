"""تست‌های جامع هسته پاسخ هوشمند (پست، استوری، دایرکت، ضداسپم کامنت، صف منظم دایرکت و مالکیت)."""

from __future__ import annotations

import json
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from product.direct.automations.models import (
    Automation,
    AutomationExecution,
    AutomationKeyword,
    AutomationResponseItem,
    CommentReplyTemplate,
    IncomingComment,
    IncomingDirectMessage,
)
from product.direct.automations.services import advance_dm_sequence, send_response_items
from product.direct.common.cache_store import clear_dm_sequence_queue
from product.direct.common.webhooks import route_webhook
from product.direct.connections.models import InstagramConnection
from product.direct.subscriptions.models import (
    SubscriptionAccount,
    SubscriptionOffer,
    SubscriptionPlan,
    UserSubscription,
)
from product.direct.tools.models import ConversationForm, FormQuestion


class AutomationsDomainTest(TestCase):
    """بررسی کامل چرخه پاسخ هوشمند، قوانین ضداسپم، حالت هر متنی، صف منظم دایرکت و ایزولاسیون."""

    def setUp(self):
        from core.models import Platform

        Platform.objects.filter(logo="").update(logo="platforms/test.png")
        User = get_user_model()
        self.user = User.objects.create_user(phone_number="09120003301", password="pass-123")
        self.other = User.objects.create_user(phone_number="09120003302", password="pass-123")

        plan = SubscriptionPlan.objects.create(
            name="پرو اتوماسیون",
            code="pro-auto-t",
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
        self.conn = InstagramConnection.objects.create(
            owner=self.user,
            username="auto_shop",
            instagram_user_id="ig-auto-01",
            status=InstagramConnection.Status.CONNECTED,
        )
        self.client.force_login(self.user)

    def test_antispam_comment_replies_requires_3_to_5_messages(self):
        base_payload = {
            "connection": str(self.conn.pk),
            "name": "قانون ضداسپم کامنت",
            "target_type": Automation.TargetType.POST,
            "post_media_id": "",
            "post_is_simulated": "False",
            "match_type": Automation.MatchType.CONTAINS,
            "reply_channel": Automation.ReplyChannel.COMMENT,
            "keywords[]": ["قیمت"],
        }
        # کمتر از ۳ پیام → رد می‌شود
        resp_two = self.client.post(
            reverse("direct:rule_create"),
            {**base_payload, "comment_replies[]": ["پیام ۱", "پیام ۲"]},
        )
        self.assertEqual(resp_two.status_code, 200)
        self.assertFalse(Automation.objects.filter(name="قانون ضداسپم کامنت").exists())

        # ۳ پیام که دوتای آن‌ها تکراری است → باید رد شود
        resp_dup = self.client.post(
            reverse("direct:rule_create"),
            {**base_payload, "comment_replies[]": ["دایرکت شد", "دایرکت شد", "ارسال گردید"]},
        )
        self.assertEqual(resp_dup.status_code, 200)
        self.assertFalse(Automation.objects.filter(name="قانون ضداسپم کامنت").exists())

        # ۳ پیام → ذخیره موفق
        resp_three = self.client.post(
            reverse("direct:rule_create"),
            {**base_payload, "comment_replies[]": ["دایرکت شد ۱", "دایرکت شد ۲", "دایرکت شد ۳"]},
        )
        self.assertEqual(resp_three.status_code, 302)
        rule = Automation.objects.get(name="قانون ضداسپم کامنت")
        self.assertEqual(rule.comment_replies.count(), 3)

    def test_match_type_any_allowed_for_story_and_rejected_for_direct(self):
        resp_dm_any = self.client.post(
            reverse("direct:rule_create"),
            {
                "connection": str(self.conn.pk),
                "name": "دایرکت هر متنی غیرمجاز",
                "target_type": Automation.TargetType.DIRECT,
                "match_type": Automation.MatchType.ANY,
                "reply_channel": Automation.ReplyChannel.DIRECT,
                "response_items_json": json.dumps([{"kind": "text", "text": "سلام", "buttons": []}]),
            },
        )
        self.assertEqual(resp_dm_any.status_code, 200)
        self.assertFalse(Automation.objects.filter(name="دایرکت هر متنی غیرمجاز").exists())

        resp_story_any = self.client.post(
            reverse("direct:rule_create"),
            {
                "connection": str(self.conn.pk),
                "name": "استوری هر متنی مجاز",
                "target_type": Automation.TargetType.STORY,
                "match_type": Automation.MatchType.ANY,
                "reply_channel": Automation.ReplyChannel.DIRECT,
                "response_items_json": json.dumps([{"kind": "text", "text": "ممنون از ریپلای!", "buttons": []}]),
            },
        )
        self.assertEqual(resp_story_any.status_code, 302)
        self.assertTrue(Automation.objects.filter(name="استوری هر متنی مجاز").exists())

    def test_rejects_mixing_form_with_other_response_items(self):
        form_obj = ConversationForm.objects.create(connection=self.conn, name="فرم سفارش", is_active=True)
        FormQuestion.objects.create(form=form_obj, position=1, prompt="نام؟", kind="text")

        resp_bad = self.client.post(
            reverse("direct:rule_create"),
            {
                "connection": str(self.conn.pk),
                "name": "ترکیب غیرمجاز فرم",
                "target_type": Automation.TargetType.DIRECT,
                "match_type": Automation.MatchType.CONTAINS,
                "reply_channel": Automation.ReplyChannel.DIRECT,
                "keywords[]": ["سفارش"],
                "response_items_json": json.dumps(
                    [
                        {"kind": "text", "text": "سلام", "buttons": []},
                        {"kind": "form", "form_id": form_obj.pk},
                    ]
                ),
            },
        )
        self.assertEqual(resp_bad.status_code, 200)
        self.assertFalse(Automation.objects.filter(name="ترکیب غیرمجاز فرم").exists())

    @patch("product.direct.common.boxapi.send_message", return_value=True)
    def test_ordered_dm_sequence_queue_advances_on_webhook_callback(self, mock_send):
        clear_dm_sequence_queue(self.conn.instagram_user_id, "ig_seq_u1")
        rule = Automation.objects.create(
            connection=self.conn,
            name="توالی ۳ پیامه",
            target_type=Automation.TargetType.DIRECT,
            match_type=Automation.MatchType.CONTAINS,
            reply_channel=Automation.ReplyChannel.DIRECT,
        )
        items = [
            AutomationResponseItem.objects.create(automation=rule, position=1, kind="text", text="اول"),
            AutomationResponseItem.objects.create(automation=rule, position=2, kind="text", text="دوم"),
            AutomationResponseItem.objects.create(automation=rule, position=3, kind="text", text="سوم"),
        ]

        # در حالت async_chain=True فقط پیام اول بلافاصله ارسال می‌شود
        ok, _ = send_response_items(
            account_id=self.conn.instagram_user_id,
            recipient_id="ig_seq_u1",
            items=items,
            async_chain=True,
        )
        self.assertTrue(ok)
        self.assertEqual(mock_send.call_count, 1)
        self.assertEqual(mock_send.call_args.kwargs["message"], "اول")

        # تأیید وبهوک برای پیام اول → ارسال پیام دوم و سپس سوم
        self.assertTrue(advance_dm_sequence(account_id=self.conn.instagram_user_id, recipient_id="ig_seq_u1"))
        self.assertEqual(mock_send.call_args.kwargs["message"], "دوم")
        self.assertTrue(advance_dm_sequence(account_id=self.conn.instagram_user_id, recipient_id="ig_seq_u1"))
        self.assertEqual(mock_send.call_args.kwargs["message"], "سوم")
        self.assertFalse(advance_dm_sequence(account_id=self.conn.instagram_user_id, recipient_id="ig_seq_u1"))

    @patch("product.direct.common.boxapi.reply_to_comment", return_value=True)
    @patch("product.direct.common.boxapi.send_private_reply", return_value=True)
    def test_comment_webhook_both_channel_and_logs_page(self, mock_dm, mock_comment):
        rule = Automation.objects.create(
            connection=self.conn,
            name="پاسخ هم‌زمان کامنت و دایرکت",
            target_type=Automation.TargetType.POST,
            match_type=Automation.MatchType.CONTAINS,
            reply_channel=Automation.ReplyChannel.BOTH,
        )
        AutomationKeyword.objects.create(automation=rule, value="لینک")
        AutomationResponseItem.objects.create(automation=rule, position=1, kind="text", text="بفرمایید لینک")
        for i in range(1, 4):
            CommentReplyTemplate.objects.create(automation=rule, text=f"دایرکت شد {i}")

        ok = route_webhook(
            {
                "event_type": "comments",
                "account_id": self.conn.instagram_user_id,
                "data": {
                    "id": "cmt_both_1",
                    "text": "لینک لطفا",
                    "media": {"id": "media_99"},
                    "from": {"id": "ig_u_c1", "username": "ali_user"},
                },
            }
        )
        self.assertTrue(ok)
        self.assertEqual(IncomingComment.objects.filter(external_comment_id="cmt_both_1").count(), 1)
        self.assertEqual(AutomationExecution.objects.filter(automation=rule).count(), 1)

        r_logs = self.client.get(reverse("direct:logs"))
        self.assertEqual(r_logs.status_code, 200)

    def test_rule_owner_isolation_blocks_other_users(self):
        rule = Automation.objects.create(
            connection=self.conn,
            name="قانون خصوصی مالک",
            target_type=Automation.TargetType.DIRECT,
            match_type=Automation.MatchType.CONTAINS,
            reply_channel=Automation.ReplyChannel.DIRECT,
        )
        self.client.force_login(self.other)
        self.assertEqual(
            self.client.get(reverse("direct:rule_edit", kwargs={"pk": rule.pk})).status_code, 404
        )
        self.assertEqual(
            self.client.post(reverse("direct:rule_delete", kwargs={"pk": rule.pk})).status_code, 404
        )
        self.assertTrue(Automation.objects.filter(pk=rule.pk).exists())
