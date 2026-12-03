"""اعتبارسنجی امضای HMAC-SHA256 و محافظت در برابر حملات Replay برای وبهوک BoxAPI."""

from __future__ import annotations

import hashlib
import hmac
import time

from product.direct.constants import WEBHOOK_REPLAY_WINDOW_SECONDS


def verify_boxapi_signature(
    raw_body: bytes,
    signature: str,
    timestamp: str,
    secret: str,
    *,
    now: float | None = None,
    max_age_seconds: int = WEBHOOK_REPLAY_WINDOW_SECONDS,
) -> tuple[bool, str]:
    """
    امضای X-BoxApi-Signature را دقیقاً طبق مستندات BoxAPI روی بایت‌های خام بدنه بررسی می‌کند:
        signed_payload = "{timestamp}.{raw_body}"
        expected = "sha256=" + HMAC_SHA256(signed_payload, secret)
    """
    if not secret:
        return True, "secret_not_configured"

    if not signature or not timestamp:
        return False, "missing_headers"

    if not timestamp.isdigit():
        return False, "invalid_timestamp"

    current_ts = time.time() if now is None else now
    if abs(current_ts - int(timestamp)) > max_age_seconds:
        return False, "timestamp_out_of_window"

    signed_payload = f"{timestamp}.".encode("utf-8") + raw_body
    digest = hmac.new(
        secret.encode("utf-8"),
        signed_payload,
        hashlib.sha256,
    ).hexdigest()
    expected = f"sha256={digest}"

    if not hmac.compare_digest(expected, signature.strip()):
        return False, "signature_mismatch"

    return True, "ok"
