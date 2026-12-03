"""بستهٔ ماژولار ویوهای پیج‌های متصل اینستاگرام، OAuth و دریافت پست/استوری."""

from .accounts import (
    connection_sync,
    connection_toggle,
    connections,
    connections_sync_all,
)
from .oauth import instagram_callback, instagram_connect
from .posts import (
    instagram_posts_load,
    instagram_posts_status,
    instagram_stories_load,
    instagram_stories_status,
)

__all__ = [
    "connection_sync",
    "connection_toggle",
    "connections",
    "connections_sync_all",
    "instagram_callback",
    "instagram_connect",
    "instagram_posts_load",
    "instagram_posts_status",
    "instagram_stories_load",
    "instagram_stories_status",
]
