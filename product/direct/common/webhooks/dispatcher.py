"""اجرای غیرمسدودکنندهٔ رویدادهای وبهوک سازگار با Gunicorn + GeventWorker بدون نیاز به Celery/Redis."""

from __future__ import annotations

import logging
import threading
from typing import Any

from django.conf import settings
from django.db import close_old_connections

from .router import route_webhook

logger = logging.getLogger(__name__)


def _run_payload(payload: dict[str, Any]) -> bool:
    """پردازش رویداد در پس‌زمینه با مدیریت تمیز کانکشن‌های دیتابیس جنگو."""
    close_old_connections()
    try:
        return route_webhook(payload)
    except Exception:
        logger.exception(
            "Unhandled error processing webhook event_id=%s event_type=%s",
            payload.get("event_id"),
            payload.get("event_type"),
        )
        return False
    finally:
        close_old_connections()


def enqueue_webhook_payload(payload: dict[str, Any], *, sync: bool = False) -> None:
    """
    رویداد وبهوک را در پس‌زمینه زمان‌بندی می‌کند تا ویوی HTTP فوراً پاسخ 200 برگرداند.
    در تست‌ها (یا وقتی WINDIRECT_WEBHOOK_SYNC=True باشد) به‌صورت سنکرون اجرا می‌شود.
    """
    if sync or getattr(settings, "WINDIRECT_WEBHOOK_SYNC", False):
        _run_payload(payload)
        return

    try:
        import gevent
        from gevent import monkey

        if monkey.is_module_patched("socket"):
            gevent.spawn(_run_payload, payload)
            return
    except ImportError:
        pass

    worker = threading.Thread(
        target=_run_payload,
        args=(payload,),
        name="windirect-webhook-worker",
        daemon=True,
    )
    worker.start()
