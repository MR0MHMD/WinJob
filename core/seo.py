"""SEO utilities (robots.txt) for WinJob 360° Super-Platform."""
from django.http import HttpResponse
from django.views.decorators.cache import cache_page
from django.views.decorators.http import require_GET


@require_GET
@cache_page(60 * 60)
def robots_txt(request):
    scheme = "https" if request.is_secure() else request.scheme
    host = request.get_host() or "winjob.ir"
    sitemap_url = f"{scheme}://{host}/sitemap.xml"

    lines = [
        "# WinJob (winjob.ir) — 360° Business Growth Super-Platform",
        "User-agent: *",
        "Allow: /",
        "Allow: /windirect/",
        "Allow: /winforward/",
        "Allow: /winads/",
        "Allow: /winmedia/",
        "Allow: /market/",
        "Allow: /blog/",
        "Allow: /influencers/channels/",
        "Allow: /content_team/",
        "Allow: /landing/",
        "Allow: /static/",
        "Allow: /media/",
        "",
        "# Private SaaS panels, auth, billing, webhooks & admin",
        "Disallow: /admin/",
        "Disallow: /support/",
        "Disallow: /accounts/",
        "Disallow: /payment/",
        "Disallow: /gateway/",
        "Disallow: /webhooks/",
        "Disallow: /notifications/",
        "Disallow: /tickets/",
        "Disallow: /gamification/",
        "Disallow: /advertisers/",
        "Disallow: /campaigns/",
        "Disallow: /direct/",
        "Disallow: /forward/",
        "Disallow: /pending",
        "Disallow: /offline/",
        "Disallow: /401/",
        "Disallow: /403/",
        "Disallow: /404/",
        "Disallow: /429/",
        "Disallow: /500/",
        "Disallow: /502/",
        "Disallow: /503/",
        "Disallow: /influencers/dashboard/",
        "Disallow: /influencers/my_channels/",
        "Disallow: /influencers/order_list/",
        "Disallow: /influencers/order_detail/",
        "Disallow: /influencers/service-rates/",
        "Disallow: /influencers/coupons/",
        "Disallow: /influencers/api/",
        "Disallow: /influencers/channel/",
        "Disallow: /influencers/report/",
        "Disallow: /market/cart/",
        "Disallow: /market/checkout/",
        "Disallow: /market/orders/",
        "Disallow: /market/seller/",
        "Disallow: /market/api/",
        "Disallow: /market/pay/",
        "Disallow: /faq/api/",
        "Disallow: /api/",
        "",
        f"Sitemap: {sitemap_url}",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")
