"""مسیرهای URL زیرساخت مشترک وین دایرکت (داشبورد، API نمودار و نقطه ورود وبهوک)."""

from django.urls import path

from .dashboard import dashboard, dashboard_chart_api
from .webhook_views import instagram_webhook

urlpatterns = [
    path("", dashboard, name="dashboard"),
    path("api/dashboard/chart/", dashboard_chart_api, name="dashboard_chart_api"),
    path("webhooks/instagram/", instagram_webhook, name="instagram_webhook"),
]
