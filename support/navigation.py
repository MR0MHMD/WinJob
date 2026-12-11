"""
موتور ناوبری چندلاینه پنل مدیریت و پشتیبانی وینجاب (Support v2)
هر لاین سایدبار اختصاصی خودش را دارد و نقش‌های کاربری فقط لاین‌های مجاز خود را می‌بینند.
"""

from accounts.models import CustomUser

LINES_META = {
    "hq": {
        "key": "hq",
        "title": "دفتر مرکزی",
        "subtitle": "فرماندهی کل وینجاب",
        "icon": "bi-grid-1x2-fill",
        "accent": "brand",
        "url_name": "support:dashboard",
    },
    "windirect": {
        "key": "windirect",
        "title": "وین دایرکت",
        "subtitle": "مانیتورینگ اتوماسیون اینستاگرام",
        "icon": "bi-chat-dots-fill",
        "accent": "direct",
        "url_name": "support:windirect_dashboard",
    },
    "forward": {
        "key": "forward",
        "title": "وین فوروارد",
        "subtitle": "مانیتورینگ ۵ پیام‌رسان",
        "icon": "bi-rocket-takeoff-fill",
        "accent": "forward",
        "url_name": "support:forward_dashboard",
    },
    "ads": {
        "key": "ads",
        "title": "وین ادز",
        "subtitle": "مدیریت تبلیغات و ناشران",
        "icon": "bi-megaphone-fill",
        "accent": "ads",
        "url_name": "support:ads_dashboard",
    },
    "media": {
        "key": "media",
        "title": "وین مدیا",
        "subtitle": "مدیریت تیم‌ها و سفارش‌های محتوا",
        "icon": "bi-camera-reels-fill",
        "accent": "media",
        "url_name": "support:media_dashboard",
    },
    "market": {
        "key": "market",
        "title": "وین مارکت",
        "subtitle": "مدیریت فروشگاه و سفارش‌ها",
        "icon": "bi-shop-window",
        "accent": "market",
        "url_name": "support:market_dashboard",
    },
}


def detect_active_line(request) -> str:
    req_line = (request.GET.get("line") or "").strip()
    if req_line in ("hq", "windirect", "forward", "ads", "media", "market"):
        return req_line
    path = request.path or ""
    if path.startswith("/support/windirect"):
        return "windirect"
    if path.startswith("/support/forward"):
        return "forward"
    if any(path.startswith(p) for p in ("/support/ads", "/support/campaigns", "/support/channels", "/support/bookings", "/support/reports")):
        return "ads"
    if any(path.startswith(p) for p in ("/support/media", "/support/content-orders", "/support/teams")):
        return "media"
    if path.startswith("/support/market"):
        return "market"
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        acc_keys = [line["key"] for line in get_accessible_lines(user)]
        if "hq" not in acc_keys and acc_keys:
            return acc_keys[0]
    return "hq"


def get_accessible_lines(user) -> list[dict]:
    """محاسبه تجمیعی (Union) لاین‌های مجاز کاربر بر اساس تمام نقش‌های سازمانی و شراکت تجاری."""
    if not user or not user.is_authenticated:
        return []
    if user.is_top_manager:
        return [
            LINES_META["hq"],
            LINES_META["windirect"],
            LINES_META["forward"],
            LINES_META["ads"],
            LINES_META["media"],
            LINES_META["market"],
        ]

    lines = []
    if user.is_windirect_partner:
        lines.append(LINES_META["windirect"])
    if user.is_winforward_partner:
        lines.append(LINES_META["forward"])
    if user.role in (CustomUser.Role.PUBLISH_MANAGER, CustomUser.Role.HUMAN_MEDIA_MANAGER, CustomUser.Role.REGIONAL_MANAGER):
        lines.append(LINES_META["ads"])
    if user.role in (CustomUser.Role.CONTENT_MANAGER, CustomUser.Role.REGIONAL_MANAGER):
        lines.append(LINES_META["media"])

    # دفتر مرکزی فعال می‌شود اگر: نقش سازمانی داشته باشد یا بیش از ۱ لاین مجاز داشته باشد
    has_org_role = user.role != CustomUser.Role.NONE
    if has_org_role or len(lines) > 1:
        return [LINES_META["hq"]] + lines
    return lines


def get_role_label(user) -> str:
    if not user or not user.is_authenticated:
        return "کاربر"
    role_map = {
        CustomUser.Role.CEO: "مدیرعامل",
        CustomUser.Role.DEVELOPER: "توسعه‌دهنده ارشد",
        CustomUser.Role.PUBLISH_MANAGER: "مدیر نشر",
        CustomUser.Role.HUMAN_MEDIA_MANAGER: "مدیر انسان‌رسانه",
        CustomUser.Role.CONTENT_MANAGER: "مدیر تولید محتوا",
        CustomUser.Role.REGIONAL_MANAGER: "مدیر استانی",
    }
    parts = []
    if user.role in role_map:
        parts.append(role_map[user.role])
    if not user.is_top_manager:
        if user.is_windirect_partner:
            parts.append("شریک وین دایرکت")
        if user.is_winforward_partner:
            parts.append("شریک وین فوروارد")
    return " · ".join(parts) if parts else "پشتیبانی"


def build_sidebar_groups(user, active_line: str) -> list[dict]:
    """تولید گروه‌های منوی سایدبار اختصاصی بر اساس لاین فعال و سطح دسترسی کاربر."""
    is_top = bool(user.is_top_manager)

    if active_line == "windirect":
        groups = [
            {
                "label": "مانیتورینگ وین دایرکت",
                "items": [
                    {"title": "داشبورد وین دایرکت", "url_name": "support:windirect_dashboard", "icon": "bi-speedometer2", "match": "windirect_dashboard"},
                    {"title": "پیج‌های متصل", "url_name": "support:windirect_pages", "icon": "bi-instagram", "match": "windirect_pages"},
                    {"title": "اتوماسیون‌ها و ابزارها", "url_name": "support:windirect_automations", "icon": "bi-lightning-charge", "match": "windirect_automations"},
                    {"title": "اجراها و خطاها", "url_name": "support:windirect_executions", "icon": "bi-activity", "match": "windirect_executions"},
                    {"title": "اشتراک‌ها و سفارش‌ها", "url_name": "support:windirect_subscriptions", "icon": "bi-gem", "match": "windirect_subscriptions"},
                    {"title": "شبکه افیلیت و بازاریابی", "url_name": "support:windirect_affiliates", "icon": "bi-diagram-3-fill", "match": "windirect_affiliates"},
                    {"title": "مدیریت کاربران", "url_name": "support:user_list", "query": "?line=windirect", "icon": "bi-people-fill", "match": "user"},
                ],
            }
        ]
        if is_top:
            groups.append({
                "label": "مالی وین دایرکت (محرمانه)",
                "items": [
                    {"title": "داشبورد مالی وین دایرکت", "url_name": "support:windirect_finance", "icon": "bi-cash-stack", "match": "windirect_finance"},
                ],
            })
        return groups

    if active_line == "forward":
        groups = [
            {
                "label": "مانیتورینگ وین فوروارد",
                "items": [
                    {"title": "داشبورد وین فوروارد", "url_name": "support:forward_dashboard", "icon": "bi-speedometer2", "match": "forward_dashboard"},
                    {"title": "جاب‌ها و ارسال‌ها", "url_name": "support:forward_jobs", "icon": "bi-send-check", "match": "forward_jobs"},
                    {"title": "کانال‌های متصل", "url_name": "support:forward_channels", "icon": "bi-broadcast-pin", "match": "forward_channels"},
                    {"title": "هاب‌های تیمی و قالب‌ها", "url_name": "support:forward_hubs", "icon": "bi-diagram-3-fill", "match": "forward_hubs"},
                    {"title": "دفترکل توکن‌ها", "url_name": "support:forward_tokens", "icon": "bi-coin", "match": "forward_tokens"},
                    {"title": "شبکه افیلیت و بازاریابی", "url_name": "support:forward_affiliates", "icon": "bi-people-fill", "match": "forward_affiliates"},
                    {"title": "مدیریت کاربران", "url_name": "support:user_list", "query": "?line=forward", "icon": "bi-people-fill", "match": "user"},
                ],
            }
        ]
        if is_top:
            groups.append({
                "label": "مالی وین فوروارد (محرمانه)",
                "items": [
                    {"title": "داشبورد مالی وین فوروارد", "url_name": "support:forward_finance", "icon": "bi-cash-stack", "match": "forward_finance"},
                ],
            })
        return groups

    if active_line == "ads":
        groups = [
            {
                "label": "مدیریت وین ادز",
                "items": [
                    {"title": "داشبورد وین ادز", "url_name": "support:ads_dashboard", "icon": "bi-speedometer2", "match": "ads_dashboard"},
                    {"title": "کمپین‌های تبلیغاتی", "url_name": "support:campaign_list", "icon": "bi-megaphone", "match": "campaign"},
                    {"title": "رزروهای تبلیغاتی", "url_name": "support:booking_list", "icon": "bi-calendar-check", "match": "booking"},
                    {"title": "کانال‌ها و ناشران", "url_name": "support:channel_list", "icon": "bi-broadcast", "match": "channel"},
                    {"title": "گزارش‌های اجرا", "url_name": "support:report_list", "icon": "bi-file-earmark-bar-graph", "match": "report"},
                    {"title": "کاربران وین ادز", "url_name": "support:user_list", "query": "?line=ads", "icon": "bi-people-fill", "match": "user"},
                ],
            }
        ]
        if is_top:
            groups.append({
                "label": "مالی وین ادز (محرمانه)",
                "items": [
                    {"title": "داشبورد مالی وین ادز", "url_name": "support:ads_finance", "icon": "bi-cash-stack", "match": "ads_finance"},
                ],
            })
        return groups

    if active_line == "media":
        return [
            {
                "label": "مدیریت وین مدیا",
                "items": [
                    {"title": "سفارش‌های تولید محتوا", "url_name": "support:media_dashboard", "icon": "bi-camera-reels", "match": "content_order"},
                    {"title": "تیم‌های تولید محتوا", "url_name": "support:team_list", "icon": "bi-people", "match": "team"},
                ],
            }
        ]

    # Default: Global HQ ("hq")
    hq_groups = [
        {
            "label": "دفتر مرکزی مدیریت",
            "items": [
                {"title": "داشبورد کل وینجاب", "url_name": "support:dashboard", "icon": "bi-grid-1x2-fill", "match": "dashboard"},
            ] + (
                [{"title": "داشبورد مالی کل (۵ لاین)", "url_name": "support:finance_dashboard", "icon": "bi-wallet2", "match": "finance_dashboard"}]
                if is_top else []
            ),
        },
        {
            "label": "عملیات مشترک",
            "items": [
                {"title": "مدیریت کاربران", "url_name": "support:user_list", "query": "?line=hq", "icon": "bi-people-fill", "match": "user"},
                {"title": "تیکت‌های پشتیبانی", "url_name": "support:ticket_list", "icon": "bi-headset", "match": "ticket"},
                {"title": "اعلان‌های سیستم", "url_name": "support:notification_list", "icon": "bi-bell", "match": "notification"},
            ],
        },
    ]

    accessible_non_hq = [ln for ln in get_accessible_lines(user) if ln["key"] != "hq"]
    if accessible_non_hq:
        line_match_map = {
            "windirect": "windirect",
            "forward": "forward",
            "ads": "ads_dashboard",
            "media": "media_dashboard",
            "market": "market_dashboard",
        }
        hq_groups.append({
            "label": "ورود به لاین‌های مجاز",
            "items": [
                {
                    "title": f"لاین {ln['title']}",
                    "url_name": ln["url_name"],
                    "icon": ln["icon"],
                    "match": line_match_map.get(ln["key"], ln["key"]),
                }
                for ln in accessible_non_hq
            ],
        })

    return hq_groups
