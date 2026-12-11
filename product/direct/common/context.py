from product.direct.common.cache_store import get_page_meta_alert
from product.direct.common.safety import get_safety_guide_url
from product.direct.connections.models import InstagramConnection


def get_user_meta_alerts(user) -> list[dict]:
    """لیست هشدارهای فعال متا برای پیج‌های متصل همین کاربر را برمی‌گرداند."""
    if not user or not getattr(user, "is_authenticated", False):
        return []
    alerts: list[dict] = []
    conns = InstagramConnection.objects.filter(
        owner=user,
        status=InstagramConnection.Status.CONNECTED,
    ).only("id", "username", "instagram_user_id")
    for conn in conns:
        if not conn.instagram_user_id:
            continue
        raw = get_page_meta_alert(conn.instagram_user_id)
        if not raw:
            continue
        alerts.append(
            {
                "connection_id": conn.pk,
                "username": conn.username,
                "account_id": conn.instagram_user_id,
                "severity": raw.get("severity", "warning"),
                "title": raw.get("title", "هشدار ارسال پیام در اینستاگرام"),
                "message": raw.get("message", ""),
                "action": raw.get("action", ""),
                "count": raw.get("count", 1),
                "detected_at": raw.get("detected_at", ""),
            }
        )
    return alerts


def owner_context(request):
    """داده‌های مشترک صفحات خصوصی وین دایرکت را آماده می‌کند."""
    return {
        "noindex": True,
        "connections_count": InstagramConnection.objects.filter(
            owner=request.user
        ).count(),
        "safety_guide_url": get_safety_guide_url(),
        "page_meta_alerts": get_user_meta_alerts(request.user),
    }
