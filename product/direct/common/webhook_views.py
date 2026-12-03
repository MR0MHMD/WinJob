"""نقطهٔ ورود وبهوک BoxAPI با بررسی امضای HMAC، جلوگیری از پردازش تکراری و اجرای غیرمسدودکننده."""

from __future__ import annotations

import hmac
import json
import logging

from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from product.direct.common.cache_store import claim_webhook_event
from product.direct.common.webhooks import enqueue_webhook_payload, verify_boxapi_signature

logger = logging.getLogger(__name__)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def instagram_webhook(request):
    """
    دریافت رویدادهای لحظه‌ای و پاسخ اکشن‌های آسنکرون از BoxAPI.

    - GET: پاسخ به چالش تأیید وبهوک (در صورت استفاده)
    - POST: بررسی امضای HMAC-SHA256، حذف رویداد تکراری بر اساس event_id،
      ارسال پردازش به پس‌زمینه (Gevent/Thread) و بازگرداندن فوری 200.
    """
    expected_secret = getattr(settings, "BOXAPI_WEBHOOK_SECRET", "").strip()

    if request.method == "GET":
        mode = request.GET.get("hub.mode")
        token = request.GET.get("hub.verify_token", "")
        challenge = request.GET.get("hub.challenge", "")
        if mode == "subscribe" and expected_secret and hmac.compare_digest(token, expected_secret):
            return HttpResponse(challenge, content_type="text/plain")
        return HttpResponse("Forbidden", status=403)

    raw_body = request.body
    signature = request.headers.get("X-BoxApi-Signature", "")
    timestamp = request.headers.get("X-BoxApi-Timestamp", "")
    header_event_id = request.headers.get("X-BoxApi-Event-Id", "").strip()

    if expected_secret:
        is_valid, reason = verify_boxapi_signature(
            raw_body=raw_body,
            signature=signature,
            timestamp=timestamp,
            secret=expected_secret,
        )
        if not is_valid:
            logger.warning("Rejected BoxAPI webhook | reason=%s", reason)
            return HttpResponse("Unauthorized", status=401)
    else:
        logger.warning("BOXAPI_WEBHOOK_SECRET is empty; accepting webhook without HMAC verification.")

    try:
        payload = json.loads(raw_body)
    except (ValueError, TypeError):
        logger.warning("Rejected BoxAPI webhook: invalid JSON body")
        return HttpResponse("Bad Request", status=400)

    if not isinstance(payload, dict):
        return HttpResponse("Bad Request", status=400)

    event_id = header_event_id or str(payload.get("event_id") or "").strip()
    if event_id and not claim_webhook_event(event_id):
        logger.info("Duplicate BoxAPI webhook ignored | event_id=%s", event_id)
        return HttpResponse("DUPLICATE_IGNORED", status=200)

    enqueue_webhook_payload(payload)
    return HttpResponse("EVENT_RECEIVED", status=200)
