"""مسیرهای URL اپ اتصالات پیج‌های اینستاگرام (مدیریت پیج‌ها، OAuth و API پست/استوری)."""

from django.urls import path

from . import views

urlpatterns = [
    path("pages/", views.connections, name="connections"),
    path("pages/connect/", views.instagram_connect, name="instagram_connect"),
    path("pages/callback/", views.instagram_callback, name="instagram_callback"),
    path("pages/sync/", views.connections_sync_all, name="connections_sync_all"),
    path("pages/<int:pk>/toggle/", views.connection_toggle, name="connection_toggle"),
    path("pages/<int:pk>/sync/", views.connection_sync, name="connection_sync"),
    path("api/pages/posts/load/", views.instagram_posts_load, name="instagram_posts_load"),
    path("api/pages/posts/status/", views.instagram_posts_status, name="instagram_posts_status"),
    path("api/pages/stories/load/", views.instagram_stories_load, name="instagram_stories_load"),
    path("api/pages/stories/status/", views.instagram_stories_status, name="instagram_stories_status"),
]
