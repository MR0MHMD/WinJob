"""سرویس تبدیل فایل‌های در انتظار قدیمی (بالای ۳۰ دقیقه) به یتیم و پاک‌سازی ایمن از فضای ابری و دیتابیس."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.db.models import Q
from django.utils import timezone

from product.direct.common import boxapi
from product.direct.constants import ORPHAN_MEDIA_GRACE_MINUTES
from .models import Automation, AutomationResponseItem, MediaUpload


def _referenced_media_ids() -> set[int]:
    return set(
        Automation.objects.exclude(media_upload_id__isnull=True).values_list("media_upload_id", flat=True)
    ) | set(
        AutomationResponseItem.objects.exclude(media_upload_id__isnull=True).values_list("media_upload_id", flat=True)
    )


def get_orphan_media_queryset(*, grace_minutes: int = ORPHAN_MEDIA_GRACE_MINUTES):
    """
    کوئری فایل‌های یتیم قابل حذف را با مهلت ایمنی (پیش‌فرض ۳۰ دقیقه) برمی‌گرداند:
    - تمام فایل‌های با وضعیت ORPHAN
    - فایل‌های PENDING که حداقل `grace_minutes` دقیقه از آپلودشان گذشته باشد
    - با حذف هر فایلی که در Automation یا AutomationResponseItem ارجاع دارد (لایه ایمنی مضاعف)
    """
    cutoff = timezone.now() - timedelta(minutes=max(0, int(grace_minutes)))
    referenced_ids = _referenced_media_ids()
    qs = MediaUpload.objects.filter(
        Q(status=MediaUpload.Status.ORPHAN)
        | Q(status=MediaUpload.Status.PENDING, created_at__lte=cutoff)
    )
    if referenced_ids:
        qs = qs.exclude(pk__in=referenced_ids)
    return qs.order_by("created_at", "pk")


def mark_stale_pending_as_orphan(*, grace_minutes: int = ORPHAN_MEDIA_GRACE_MINUTES) -> int:
    """فایل‌های «در انتظار» قدیمی‌تر از مهلت ایمنی (بدون ارجاع) را به وضعیت یتیم (ORPHAN) تغییر می‌دهد."""
    cutoff = timezone.now() - timedelta(minutes=max(0, int(grace_minutes)))
    referenced_ids = _referenced_media_ids()
    qs = MediaUpload.objects.filter(
        status=MediaUpload.Status.PENDING,
        created_at__lte=cutoff,
    )
    if referenced_ids:
        qs = qs.exclude(pk__in=referenced_ids)
    return qs.update(status=MediaUpload.Status.ORPHAN)


def cleanup_orphan_media_uploads(
    *,
    grace_minutes: int = ORPHAN_MEDIA_GRACE_MINUTES,
    dry_run: bool = False,
) -> dict[str, Any]:
    """
    ۱) فایل‌های PENDING قدیمی‌تر از `grace_minutes` دقیقه را به ORPHAN تبدیل می‌کند.
    ۲) تمام فایل‌های ORPHAN بدون ارجاع را از فضای ابری BoxAPI و سپس دیتابیس حذف می‌کند.
    """
    if dry_run:
        items = list(get_orphan_media_queryset(grace_minutes=grace_minutes))
        pending_count = sum(1 for i in items if i.status == MediaUpload.Status.PENDING)
        return {
            "marked_orphan": pending_count,
            "checked": len(items),
            "deleted": 0,
            "failed": 0,
            "freed_bytes": sum(int(i.file_size or 0) for i in items),
            "dry_run": True,
        }

    marked_orphan = mark_stale_pending_as_orphan(grace_minutes=grace_minutes)
    referenced_ids = _referenced_media_ids()
    qs = MediaUpload.objects.filter(status=MediaUpload.Status.ORPHAN)
    if referenced_ids:
        qs = qs.exclude(pk__in=referenced_ids)
    items = list(qs.order_by("created_at", "pk"))

    deleted = 0
    failed = 0
    freed_bytes = 0
    for item in items:
        ok = boxapi.delete_file(item.boxapi_file_id)
        if ok:
            freed_bytes += int(item.file_size or 0)
            item.delete()
            deleted += 1
        else:
            failed += 1

    return {
        "marked_orphan": marked_orphan,
        "checked": len(items),
        "deleted": deleted,
        "failed": failed,
        "freed_bytes": freed_bytes,
        "dry_run": False,
    }
