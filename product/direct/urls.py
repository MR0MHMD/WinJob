"""تجمیع مرکزی مسیرهای ۵ اپ وین دایرکت (همگی زیر پیشوند /windirect/)."""

from product.direct.automations.urls import urlpatterns as automation_urls
from product.direct.common.urls import urlpatterns as common_urls
from product.direct.connections.urls import urlpatterns as connection_urls
from product.direct.subscriptions.urls import urlpatterns as subscription_urls
from product.direct.tools.urls import urlpatterns as tool_urls

app_name = "direct"

urlpatterns = (
    common_urls
    + connection_urls
    + automation_urls
    + tool_urls
    + subscription_urls
)
