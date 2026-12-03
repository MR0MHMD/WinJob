"""Dynamic XML Sitemaps for WinJob 360° Super-Platform."""
from datetime import datetime
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from blog.models import Post
from content_team.models import ContentTeam
from core.models import Platform
from influencers.models import Channel
from market.models import Product


def _to_gregorian(dt):
    """Convert jdatetime.datetime/date to standard Python Gregorian datetime/date for ISO-8601 XML."""
    if dt is None:
        return None
    if hasattr(dt, "togregorian"):
        try:
            return dt.togregorian()
        except Exception:
            return None
    if isinstance(dt, datetime):
        return dt
    return None


class StaticPagesSitemap(Sitemap):
    protocol = "https"
    changefreq = "weekly"

    _PAGES = [
        ("core:home", 1.0, "daily"),
        ("core:winforward_landing", 0.95, "weekly"),
        ("core:windirect_landing", 0.95, "weekly"),
        ("core:winads_landing", 0.90, "daily"),
        ("core:content_production_landing", 0.90, "weekly"),
        ("market:landing", 0.90, "daily"),
        ("blog:list", 0.85, "daily"),
        ("content_team:team_list", 0.80, "weekly"),
        ("core:about", 0.65, "monthly"),
        ("core:help", 0.65, "monthly"),
        ("core:faq", 0.65, "monthly"),
        ("core:contact", 0.60, "monthly"),
        ("core:terms", 0.50, "yearly"),
    ]

    def items(self):
        return self._PAGES

    def location(self, item):
        return reverse(item[0])

    def priority(self, item):
        return item[1]

    def changefreq(self, item):
        return item[2]


class PlatformLandingSitemap(Sitemap):
    protocol = "https"
    changefreq = "weekly"
    priority = 0.85

    def items(self):
        return Platform.objects.filter(is_active=True).order_by("id")


class BlogPostSitemap(Sitemap):
    protocol = "https"
    changefreq = "weekly"
    priority = 0.80

    def items(self):
        return Post.objects.filter(status=Post.Status.PUBLISHED).order_by("-created_at")

    def lastmod(self, obj):
        return _to_gregorian(obj.updated_at or obj.created_at)


class WinAdsChannelSitemap(Sitemap):
    protocol = "https"
    changefreq = "daily"
    priority = 0.75

    def items(self):
        return Channel.objects.filter(status="approved", is_active=True).order_by("-updated_at")

    def lastmod(self, obj):
        return _to_gregorian(obj.updated_at or obj.created_at)


class WinMediaTeamSitemap(Sitemap):
    protocol = "https"
    changefreq = "weekly"
    priority = 0.75

    def items(self):
        return ContentTeam.objects.filter(is_active=True).order_by("-updated_at")

    def lastmod(self, obj):
        return _to_gregorian(obj.updated_at or obj.created_at)


class WinMarketProductSitemap(Sitemap):
    protocol = "https"
    changefreq = "daily"
    priority = 0.80

    def items(self):
        return Product.objects.filter(status=Product.Status.ACTIVE).order_by("-updated_at")

    def location(self, obj):
        return reverse("market:product_detail", kwargs={"slug": obj.slug, "pk": obj.pk})

    def lastmod(self, obj):
        return _to_gregorian(obj.updated_at or obj.created_at)


SITEMAPS = {
    "static": StaticPagesSitemap,
    "platforms": PlatformLandingSitemap,
    "blog": BlogPostSitemap,
    "winads": WinAdsChannelSitemap,
    "winmedia": WinMediaTeamSitemap,
    "winmarket": WinMarketProductSitemap,
}
