"""تست‌های جامع اپ ابزارهای تعاملی وین دایرکت: ویترین‌ساز، فرم‌ساز، تنظیمات رکوردها، جدول دیتابیسی و اکسل دو‌شیتی."""

from __future__ import annotations

import json
from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

import openpyxl
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from product.direct.automations.models import (
    Automation,
    AutomationKeyword,
    AutomationResponseItem,
)
from product.direct.common.cache_store import clear_form_draft, get_form_draft
from product.direct.common.webhooks import route_webhook
from product.direct.connections.models import InstagramConnection
from product.direct.constants import FORM_CANCEL_PAYLOAD
from product.direct.subscriptions.models import (
    SubscriptionAccount,
    SubscriptionOffer,
    SubscriptionPlan,
    UserSubscription,
)
from product.direct.tools.models import (
    ConversationForm,
    FormQuestion,
    FormSubmission,
    Showcase,
    ShowcaseCard,
)


class ToolsDomainTest(TestCase):
    """بررسی کامل ویترین‌ساز، فرم‌ساز، حالت کش/دیتابیس، سیاست‌های تکرار، جدول دیتابیسی، اکسل و ایزولاسیون."""

    def setUp(self):
        from core.models import Platform

        Platform.objects.filter(logo="").update(logo="platforms/test.png")
        User = get_user_model()
        self.user = User.objects.create_user(phone_number="09120004401", password="pass-123")
        self.other = User.objects.create_user(phone_number="09120004402", password="pass-123")

        plan = SubscriptionPlan.objects.create(
            name="پرو ابزارها",
            code="pro-tools-t",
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
            username="tools_shop",
            instagram_user_id="ig-tools-01",
            status=InstagramConnection.Status.CONNECTED,
        )
        self.client.force_login(self.user)

    def _make_dm_form_rule(self, form_obj: ConversationForm, keyword: str) -> Automation:
        rule = Automation.objects.create(
            connection=self.conn,
            name=f"شروع {form_obj.name}",
            target_type=Automation.TargetType.DIRECT,
            match_type=Automation.MatchType.CONTAINS,
            reply_channel=Automation.ReplyChannel.DIRECT,
        )
        AutomationKeyword.objects.create(automation=rule, value=keyword)
        AutomationResponseItem.objects.create(
            automation=rule,
            position=1,
            kind=Automation.DirectKind.FORM,
            conversation_form=form_obj,
        )
        return rule

    def _send_dm(self, sender_id: str, text: str, mid: str) -> bool:
        return route_webhook(
            {
                "event_type": "messaging",
                "account_id": self.conn.instagram_user_id,
                "data": {
                    "messaging": [
                        {
                            "sender": {"id": sender_id},
                            "recipient": {"id": "ig_page"},
                            "message": {"mid": mid, "text": text},
                        }
                    ]
                },
            }
        )

    def test_showcase_crud_elements_and_owner_isolation(self):
        sc = Showcase.objects.create(connection=self.conn, name="کالکشن ویژه", is_active=True)
        ShowcaseCard.objects.create(
            showcase=sc,
            position=1,
            title="محصول اول",
            subtitle="توضیح کوتاه",
            image_url="https://example.com/p1.jpg",
            buttons=[{"title": "خرید", "has_url": True, "url": "https://example.com/buy"}],
        )
        elements = sc.to_boxapi_elements()
        self.assertEqual(len(elements), 1)
        self.assertEqual(elements[0]["title"], "محصول اول")

        self.assertEqual(
            self.client.get(reverse("direct:asset_list", kwargs={"kind": "showcases"})).status_code,
            200,
        )
        self.client.force_login(self.other)
        self.assertEqual(
            self.client.get(reverse("direct:asset_edit", kwargs={"kind": "showcases", "pk": sc.pk})).status_code,
            404,
        )

    def test_form_studio_saves_all_record_settings(self):
        resp = self.client.post(
            reverse("direct:asset_create", kwargs={"kind": "forms"}),
            {
                "name": "فرم مشاوره",
                "connection": str(self.conn.pk),
                "cancel_keyword": "انصراف",
                "completion_text": "ثبت شد!",
                "save_incomplete": "on",
                "duplicate_policy": ConversationForm.DuplicatePolicy.OVERWRITE,
                "already_submitted_text": "قبلاً ثبت شده.",
                "session_timeout_minutes": "360",
                "questions_json": json.dumps(
                    [
                        {"prompt": "نام کامل", "kind": "text", "options": ""},
                        {"prompt": "شماره تماس", "kind": "phone", "options": ""},
                    ],
                    ensure_ascii=False,
                ),
            },
        )
        self.assertEqual(resp.status_code, 302)
        f = ConversationForm.objects.get(name="فرم مشاوره")
        self.assertTrue(f.save_incomplete)
        self.assertEqual(f.duplicate_policy, ConversationForm.DuplicatePolicy.OVERWRITE)
        self.assertEqual(f.session_timeout_minutes, 360)
        self.assertEqual(f.questions.count(), 2)

    @patch("product.direct.common.boxapi.send_message", return_value=True)
    def test_form_cache_only_mode_cancel_and_overwrite_and_block(self, mock_send):
        # 1) save_incomplete=False + cancel -> 0 DB rows
        sender1 = "ig_t_cancel"
        clear_form_draft(self.conn.pk, sender1)
        f_clean = ConversationForm.objects.create(
            connection=self.conn,
            name="فرم تمیز",
            cancel_keyword="لغو",
            save_incomplete=False,
            duplicate_policy=ConversationForm.DuplicatePolicy.OVERWRITE,
            is_active=True,
        )
        FormQuestion.objects.create(form=f_clean, position=1, prompt="نام؟", kind="text")
        FormQuestion.objects.create(form=f_clean, position=2, prompt="شهر؟", kind="text")
        self._make_dm_form_rule(f_clean, "فرم۱")

        self._send_dm(sender1, "فرم۱", "m1")
        self._send_dm(sender1, "رضا", "m2")
        self.assertEqual(FormSubmission.objects.filter(sender_id=sender1).count(), 0)
        self.assertIsNotNone(get_form_draft(self.conn.pk, sender1))

        # لغو با دکمه
        route_webhook(
            {
                "event_type": "messaging_postbacks",
                "account_id": self.conn.instagram_user_id,
                "data": {
                    "sender": {"id": sender1},
                    "postback": {"title": "انصراف", "payload": FORM_CANCEL_PAYLOAD},
                },
            }
        )
        self.assertEqual(FormSubmission.objects.filter(sender_id=sender1).count(), 0)
        self.assertIsNone(get_form_draft(self.conn.pk, sender1))

        # 2) تکمیل و سپس ویرایش رکورد قبلی (OVERWRITE)
        sender2 = "ig_t_ow"
        clear_form_draft(self.conn.pk, sender2)
        self._send_dm(sender2, "فرم۱", "m3")
        self._send_dm(sender2, "سارا", "m4")
        self._send_dm(sender2, "تهران", "m5")
        self.assertEqual(FormSubmission.objects.filter(form=f_clean, sender_id=sender2).count(), 1)

        self._send_dm(sender2, "فرم۱", "m6")
        self._send_dm(sender2, "سارا کریمی", "m7")
        self._send_dm(sender2, "شیراز", "m8")
        qs = FormSubmission.objects.filter(form=f_clean, sender_id=sender2)
        self.assertEqual(qs.count(), 1)
        self.assertEqual(qs.first().answers, ["سارا کریمی", "شیراز"])

        # 3) جلوگیری از تکرار (BLOCK)
        sender3 = "ig_t_blk"
        clear_form_draft(self.conn.pk, sender3)
        f_blk = ConversationForm.objects.create(
            connection=self.conn,
            name="فرم مسابقه",
            save_incomplete=False,
            duplicate_policy=ConversationForm.DuplicatePolicy.BLOCK,
            already_submitted_text="قبلاً شرکت کرده‌اید.",
            is_active=True,
        )
        FormQuestion.objects.create(form=f_blk, position=1, prompt="کد؟", kind="text")
        self._make_dm_form_rule(f_blk, "مسابقه")

        self._send_dm(sender3, "مسابقه", "m9")
        self._send_dm(sender3, "ABC", "m10")
        mock_send.reset_mock()
        self._send_dm(sender3, "مسابقه", "m11")
        self.assertEqual(mock_send.call_count, 1)
        self.assertEqual(mock_send.call_args.kwargs.get("message"), "قبلاً شرکت کرده‌اید.")
        self.assertIsNone(mock_send.call_args.kwargs.get("buttons"))

    def test_database_table_search_bulk_delete_and_2sheet_deduplicated_excel(self):
        form_obj = ConversationForm.objects.create(connection=self.conn, name="فرم دیتابیس", is_active=True)
        FormQuestion.objects.create(form=form_obj, position=1, prompt="نام کامل", kind="text")
        FormQuestion.objects.create(form=form_obj, position=2, prompt="سن", kind="number")

        s1 = FormSubmission.objects.create(
            form=form_obj,
            connection=self.conn,
            sender_id="ig_e1",
            status=FormSubmission.Status.COMPLETED,
            schema={"questions": [{"id": 10, "prompt": "نام کامل", "kind": "text"}, {"id": 11, "prompt": "سن", "kind": "number"}]},
            answers=["محمد", "28"],
            completed_at=timezone.now(),
        )
        s2 = FormSubmission.objects.create(
            form=form_obj,
            connection=self.conn,
            sender_id="ig_e2",
            status=FormSubmission.Status.COMPLETED,
            schema={"questions": [{"id": 99, "prompt": "نام کامل", "kind": "text"}, {"id": 100, "prompt": "سن", "kind": "number"}]},
            answers=["مینا", "31"],
            completed_at=timezone.now(),
        )

        # جدول دیتابیسی و جستجو
        r_db = self.client.get(reverse("direct:submissions", kwargs={"pk": form_obj.pk}) + "?q=مینا")
        self.assertEqual(r_db.status_code, 200)
        html = r_db.content.decode("utf-8")
        self.assertIn("مینا", html)
        self.assertNotIn("محمد", html)

        # اکسل دو‌شیتی بدون ستون تکراری
        r_xl = self.client.get(reverse("direct:export_submissions", kwargs={"pk": form_obj.pk}))
        self.assertEqual(r_xl.status_code, 200)
        wb = openpyxl.load_workbook(BytesIO(r_xl.content))
        self.assertEqual(wb.sheetnames, ["پاسخ‌های فرم", "خلاصه و آمار"])
        ws = wb["پاسخ‌های فرم"]
        self.assertEqual(ws.max_column, 8)
        self.assertEqual(ws.cell(5, 7).value, "محمد")
        self.assertEqual(ws.cell(5, 8).value, 28)
        self.assertEqual(ws.cell(6, 7).value, "مینا")
        self.assertEqual(ws.cell(6, 8).value, 31)

        # حذف تکی و دسته‌جمعی
        self.client.post(reverse("direct:submission_delete", kwargs={"pk": s1.pk}))
        self.assertFalse(FormSubmission.objects.filter(pk=s1.pk).exists())
        self.client.post(
            reverse("direct:submissions_bulk_delete", kwargs={"pk": form_obj.pk}),
            {"selected_ids": [str(s2.pk)]},
        )
        self.assertEqual(FormSubmission.objects.filter(form=form_obj).count(), 0)
