"""تست‌های جامع اپ اتصالات اینستاگرام: لیست پیج‌ها، تغییر وضعیت، همگام‌سازی و ایزولاسیون مالکیت."""

from __future__ import annotations

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from product.direct.connections.models import InstagramConnection


class ConnectionsDomainTest(TestCase):
    """بررسی کامل مدیریت پیج‌های متصل، کنترل دسترسی مالکیت و نقاط اتصال رسانه."""

    def setUp(self):
        from core.models import Platform

        Platform.objects.filter(logo="").update(logo="platforms/test.png")
        User = get_user_model()
        self.owner = User.objects.create_user(phone_number="09120002201", password="pass-123")
        self.other = User.objects.create_user(phone_number="09120002202", password="pass-123")

        self.conn = InstagramConnection.objects.create(
            owner=self.owner,
            username="owner_page",
            instagram_user_id="ig-conn-owner-1",
            status=InstagramConnection.Status.CONNECTED,
        )
        self.client.force_login(self.owner)

    def test_connections_list_renders_and_shows_owned_page_only(self):
        InstagramConnection.objects.create(
            owner=self.other,
            username="secret_other_page",
            instagram_user_id="ig-conn-other-1",
            status=InstagramConnection.Status.CONNECTED,
        )
        resp = self.client.get(reverse("direct:connections"))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertIn("owner_page", html)
        self.assertNotIn("secret_other_page", html)

    @patch("product.direct.common.boxapi.set_account_active", return_value=True)
    def test_toggle_connection_status_and_owner_isolation(self, mock_set_active):
        toggle_url = reverse("direct:connection_toggle", kwargs={"pk": self.conn.pk})
        resp = self.client.post(toggle_url)
        self.assertEqual(resp.status_code, 302)
        self.conn.refresh_from_db()
        self.assertEqual(self.conn.status, InstagramConnection.Status.DISCONNECTED)

        # کاربر غیرمالک نباید بتواند وضعیت پیج مالک را تغییر دهد
        self.client.force_login(self.other)
        resp_forbidden = self.client.post(toggle_url)
        self.assertEqual(resp_forbidden.status_code, 404)

    @patch("product.direct.connections.views.posts.request_list_posts", return_value=True)
    def test_posts_loader_enforces_ownership(self, mock_req):
        url = reverse("direct:instagram_posts_load")
        resp = self.client.post(url, {"connection_id": str(self.conn.pk)})
        self.assertEqual(resp.status_code, 200)

        self.client.force_login(self.other)
        resp_other = self.client.post(url, {"connection_id": str(self.conn.pk)})
        self.assertEqual(resp_other.status_code, 404)
