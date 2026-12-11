"""مسیرهای URL زیرساخت مشترک وین دایرکت (داشبورد، API نمودار، بستن هشدار متا و نقطه ورود وبهوک)."""

from django.urls import path

from .dashboard import dashboard, dashboard_chart_api, dismiss_meta_alert
from .webhook_views import instagram_webhook

urlpatterns = [
    path("", dashboard, name="dashboard"),
    path("api/dashboard/chart/", dashboard_chart_api, name="dashboard_chart_api"),
    path("alerts/<int:connection_id>/dismiss/", dismiss_meta_alert, name="dismiss_meta_alert"),
    path("webhooks/instagram/", instagram_webhook, name="instagram_webhook"),
]
