"""ایجاد ۱۰ دسته‌بندی جامع و برچسب‌های پایه اکوسیستم ۳۶۰ درجه وینجاب."""
from django.core.management.base import BaseCommand
from django.db import transaction

from blog.models import BlogCategory, BlogTags

CATEGORIES = (
    ("اتوماسیون و دایرکت هوشمند", "instagram-automation", "آموزش‌های دایرکت خودکار، سناریونویسی و وین‌دایرکت", "bi-chat-dots-fill", 1),
    ("رشد اینستاگرام و شبکه‌های اجتماعی", "social-media-growth", "الگوریتم، افزایش تعامل، ریلز و جذب فالوور واقعی", "bi-graph-up-arrow", 2),
    ("تبلیغات و کمپین‌های دیجیتال", "digital-advertising", "طراحی، اجرا و بهینه‌سازی کمپین‌های تبلیغاتی در وین‌ادز", "bi-megaphone-fill", 3),
    ("تبلیغات در پیام‌رسان‌ها و تلگرام", "messenger-advertising", "انتخاب کانال، تعرفه‌گذاری و بازدهی تبلیغات در پیام‌رسان‌ها", "bi-send-fill", 4),
    ("تولید محتوا و تیم‌های خلاق", "content-production", "سناریو، تدوین، طراحی بصری و همکاری با تیم‌های وین‌مدیا", "bi-camera-reels-fill", 5),
    ("فروش آنلاین و افزایش نرخ تبدیل", "online-sales-cro", "قیف فروش، تبدیل مخاطب به مشتری و راهکارهای وین‌مارکت", "bi-bag-check-fill", 6),
    ("سئو و بازاریابی محتوایی", "seo-content-marketing", "جذب ترافیک ارگانیک، استراتژی محتوا و برندینگ آنلاین", "bi-search", 7),
    ("تحلیل داده و سنجش عملکرد", "marketing-analytics", "شاخص‌های کلیدی (KPI)، تحلیل نرخ کلیک و بازگشت سرمایه", "bi-bar-chart-line-fill", 8),
    ("ابزارها و راهنمای وینجاب", "winjob-guides", "آموزش کار با امکانات و آپدیت‌های محصولات وینجاب", "bi-stars", 9),
    ("اخبار و قوانین پلتفرم‌ها", "platform-news-rules", "قوانین جدید متا، اینستاگرام، تلگرام و نکات ایمنی حساب", "bi-shield-check", 10),
)

DEFAULT_TAGS = (
    "وین دایرکت",
    "دایرکت هوشمند",
    "قوانین متا ۲۰۲۶",
    "امنیت پیج اینستاگرام",
    "رشد پیج اینستاگرام",
    "الگوریتم اینستاگرام",
    "تبلیغات اینستاگرام",
    "تبلیغات تلگرام",
    "وین ادز",
    "وین فوروارد",
    "وین مدیا",
    "وین مارکت",
    "تولید محتوا",
    "افزایش فروش آنلاین",
    "نرخ تبدیل",
    "سئو و محتوا",
)


class Command(BaseCommand):
    help = "ایجاد یا به‌روزرسانی ۱۰ دسته‌بندی جامع و برچسب‌های پایه بلاگ وینجاب."

    def handle(self, *args, **options):
        created_count = 0
        updated_count = 0
        tags_created = 0
        with transaction.atomic():
            for name, slug, desc, icon, order in CATEGORIES:
                obj, created = BlogCategory.objects.update_or_create(
                    slug=slug,
                    defaults={
                        "name": name,
                        "description": desc,
                        "icon": icon,
                        "order": order,
                    },
                )
                if created:
                    created_count += 1
                else:
                    updated_count += 1
                self.stdout.write(f"{obj.pk} | {obj.name} ({obj.slug})")

            for tag_name in DEFAULT_TAGS:
                if not BlogTags.objects.filter(name=tag_name).exists():
                    BlogTags.objects.create(name=tag_name)
                    tags_created += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"پایان: {created_count} دسته‌بندی جدید، {updated_count} دسته‌بندی به‌روزرسانی و {tags_created} برچسب پایه ساخته شد."
            )
        )
