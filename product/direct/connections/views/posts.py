"""ویوهای AJAX دریافت و بررسی وضعیت لیست پست‌های اینستاگرام با کش اشتراکی بین ورکرها."""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods, require_POST

from product.direct.common.boxapi import request_list_posts, request_list_stories
from product.direct.common.cache_store import (
    clear_posts_cache,
    get_posts_cache,
    posts_cache_key,
    clear_stories_cache,
    get_stories_cache,
    set_posts_cache,
    set_stories_cache,
    stories_cache_key,
)
from product.direct.connections.models import InstagramConnection
from product.direct.constants import BOXAPI_POSTS_DEFAULT_LIMIT


@login_required(login_url="accounts:login")
@require_POST
def instagram_posts_load(request):
    """درخواست آسنکرون لیست پست‌ها را به BoxAPI ارسال و وضعیت loading را در کش اشتراکی ثبت می‌کند."""
    connection_id = request.POST.get("connection_id")
    if not connection_id:
        return JsonResponse({"success": False, "message": "شناسهٔ پیج ارسال نشده است."}, status=400)

    connection = get_object_or_404(
        InstagramConnection,
        pk=connection_id,
        owner=request.user,
    )

    if not connection.instagram_user_id or connection.status != InstagramConnection.Status.CONNECTED:
        return JsonResponse(
            {"success": False, "message": "این پیج به صورت رسمی به اینستاگرام متصل نیست."},
            status=400,
        )

    account_id = connection.instagram_user_id
    clear_posts_cache(account_id)
    set_posts_cache(account_id, {"status": "loading"})

    if not request_list_posts(account_id, limit=BOXAPI_POSTS_DEFAULT_LIMIT):
        set_posts_cache(
            account_id,
            {"status": "failed", "message": "درخواست به سرور ابری ناموفق بود."},
        )
        return JsonResponse(
            {"success": False, "message": "درخواست لیست پست‌ها ناموفق بود."},
            status=500,
        )

    return JsonResponse(
        {
            "success": True,
            "message": "درخواست ثبت شد. در حال دریافت پست‌ها...",
            "cache_key": posts_cache_key(account_id),
        }
    )


@login_required(login_url="accounts:login")
@require_http_methods(["GET"])
def instagram_posts_status(request):
    """وضعیت لیست پست‌ها را از کش اشتراکی بین ورکرها می‌خواند (برای Polling فرانت‌اند)."""
    connection_id = request.GET.get("connection_id")
    if not connection_id:
        return JsonResponse({"success": False, "message": "شناسهٔ پیج ارسال نشده است."}, status=400)

    connection = get_object_or_404(
        InstagramConnection,
        pk=connection_id,
        owner=request.user,
    )

    if not connection.instagram_user_id:
        return JsonResponse({"success": False, "message": "این پیج به اینستاگرام متصل نیست."}, status=400)

    cached = get_posts_cache(connection.instagram_user_id)
    if not cached:
        return JsonResponse({"status": "not_started", "message": "درخواستی ثبت نشده است."})

    status = cached.get("status")
    if status == "loading":
        return JsonResponse({"status": "loading", "message": "در حال دریافت پست‌ها..."})
    if status == "failed":
        return JsonResponse({"status": "failed", "message": cached.get("message", "خطا در دریافت پست‌ها.")})
    if status == "ready":
        posts = cached.get("posts", [])
        return JsonResponse({"status": "ready", "posts": posts, "count": len(posts)})

    return JsonResponse({"status": "unknown", "message": "وضعیت ناشناخته."})


@login_required(login_url="accounts:login")
@require_POST
def instagram_stories_load(request):
    """درخواست آسنکرون لیست استوری‌های فعال را به BoxAPI ارسال و وضعیت loading را در کش ثبت می‌کند."""
    connection_id = request.POST.get("connection_id")
    if not connection_id:
        return JsonResponse({"success": False, "message": "شناسهٔ پیج ارسال نشده است."}, status=400)

    connection = get_object_or_404(
        InstagramConnection,
        pk=connection_id,
        owner=request.user,
    )

    if not connection.instagram_user_id or connection.status != InstagramConnection.Status.CONNECTED:
        return JsonResponse(
            {"success": False, "message": "این پیج به صورت رسمی به اینستاگرام متصل نیست."},
            status=400,
        )

    account_id = connection.instagram_user_id
    clear_stories_cache(account_id)
    set_stories_cache(account_id, {"status": "loading"})

    if not request_list_stories(account_id, limit=BOXAPI_POSTS_DEFAULT_LIMIT):
        set_stories_cache(
            account_id,
            {"status": "failed", "message": "درخواست به سرور ابری ناموفق بود."},
        )
        return JsonResponse(
            {"success": False, "message": "درخواست لیست استوری‌ها ناموفق بود."},
            status=500,
        )

    return JsonResponse(
        {
            "success": True,
            "message": "درخواست ثبت شد. در حال دریافت استوری‌های فعال...",
            "cache_key": stories_cache_key(account_id),
        }
    )


@login_required(login_url="accounts:login")
@require_http_methods(["GET"])
def instagram_stories_status(request):
    """وضعیت لیست استوری‌های فعال را از کش اشتراکی می‌خواند (برای Polling فرانت‌اند)."""
    connection_id = request.GET.get("connection_id")
    if not connection_id:
        return JsonResponse({"success": False, "message": "شناسهٔ پیج ارسال نشده است."}, status=400)

    connection = get_object_or_404(
        InstagramConnection,
        pk=connection_id,
        owner=request.user,
    )

    if not connection.instagram_user_id:
        return JsonResponse({"success": False, "message": "این پیج به اینستاگرام متصل نیست."}, status=400)

    cached = get_stories_cache(connection.instagram_user_id)
    if not cached:
        return JsonResponse({"status": "not_started", "message": "درخواستی ثبت نشده است."})

    status = cached.get("status")
    if status == "loading":
        return JsonResponse({"status": "loading", "message": "در حال دریافت استوری‌های فعال..."})
    if status == "failed":
        return JsonResponse({"status": "failed", "message": cached.get("message", "خطا در دریافت استوری‌ها.")})
    if status == "ready":
        stories = cached.get("stories", [])
        return JsonResponse({"status": "ready", "stories": stories, "count": len(stories)})

    return JsonResponse({"status": "unknown", "message": "وضعیت ناشناخته."})
