"""کنترل مشترک دسترسی زمانی و سقف پیج در پنل و موتور اجرا (زیر پرچم واحد پاسخ هوشمند)."""

from django.core.exceptions import ValidationError
from product.direct.connections.models import InstagramConnection
from .services import current_period

FEATURE_LABELS = {
    "smart_reply": "پاسخ هوشمند",
    "smart_comments": "پاسخ هوشمند",
    "smart_direct": "پاسخ هوشمند",
    "showcases": "ویترین‌ساز",
    "forms": "فرم‌ساز",
}


def has_feature(period, feature: str) -> bool:
    """در معماری یکپارچه، کامنت و دایرکت هر دو زیر پرچم واحد «پاسخ هوشمند» بررسی می‌شوند."""
    if period is None:
        return False
    caps = period.capabilities or {}
    if feature in ("smart_reply", "smart_comments", "smart_direct"):
        return bool(caps.get("smart_comments") or caps.get("smart_direct"))
    return bool(caps.get(feature, False))


def require_feature(user, feature):
    """امکان را از نسخهٔ خریداری‌شده و زمان واقعی بررسی می‌کند."""
    period = current_period(user)
    if period is None:
        raise ValidationError(
            "برای استفاده از وین دایرکت، دورهٔ رایگان یا یک اشتراک را فعال کنید."
        )
    if not has_feature(period, feature):
        label = FEATURE_LABELS.get(feature, feature)
        raise ValidationError(
            f"اشتراک شما به {label} دسترسی ندارد؛ پلن را ارتقا دهید."
        )
    return period


def allowed_connection_ids(user, period=None):
    """پیج‌های متصل قدیمی‌تر تا سقف اشتراک فعال مجاز به اجرا هستند."""
    period = period or current_period(user)
    if not period:
        return []
    return list(
        InstagramConnection.objects.filter(
            owner=user,
            status__in=[
                InstagramConnection.Status.CONNECTED,
                InstagramConnection.Status.SIMULATED,
            ],
        )
        .order_by("pk")
        .values_list("pk", flat=True)[: int(period.capabilities.get("max_pages", 0))]
    )


def require_connection(connection, feature):
    """موتور اجرا علاوه بر قابلیت، حساب و سقف پیج را بررسی می‌کند."""
    period = require_feature(connection.owner, feature)
    if connection.pk not in allowed_connection_ids(connection.owner, period):
        raise ValidationError(
            "این پیج غیرفعال یا خارج از سقف پیج‌های اشتراک است. پیج‌های اضافی را قطع کنید."
        )
    return period
