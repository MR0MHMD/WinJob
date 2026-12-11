"""Context processor for WinJob Support v2 (Per-line sidebar + line switcher + multi-role support)."""
from support.navigation import (
    LINES_META,
    build_sidebar_groups,
    detect_active_line,
    get_accessible_lines,
    get_role_label,
)


def support_menu(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated or not getattr(user, "has_support_access", False):
        return {}

    accessible_lines = get_accessible_lines(user)
    accessible_keys = [ln["key"] for ln in accessible_lines]

    active_line_key = detect_active_line(request)
    if active_line_key not in accessible_keys and accessible_keys:
        active_line_key = accessible_keys[0]

    sidebar_groups = build_sidebar_groups(user, active_line_key)
    role_label = get_role_label(user)

    # Backwards-compatible grouped dict for legacy support templates during phased migration
    legacy_grouped = {}
    for idx, grp in enumerate(sidebar_groups):
        legacy_grouped[f"sec_{idx}"] = {
            "label": grp["label"],
            "items": [
                {
                    "title": it["title"],
                    "url_name": it["url_name"],
                    "bi_icon": it["icon"],
                    "url_prefix": it["match"],
                }
                for it in grp["items"]
            ],
        }

    return {
        "support_active_line": LINES_META.get(active_line_key, LINES_META["hq"]),
        "support_line_switcher": accessible_lines,
        "support_sidebar_groups": sidebar_groups,
        "support_user_role_label": role_label,
        "support_menu_grouped": legacy_grouped,
    }
