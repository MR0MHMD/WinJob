"""دستور شبانه یکپارچه وین دایرکت (ساعت ۲۳:۵۵): قطع پیج‌های منقضی‌شده، کاهش سقف پیج و پاک‌سازی فایل‌های یتیم."""

from __future__ import annotations

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from product.direct.automations.services_media import cleanup_orphan_media_uploads
from product.direct.common import boxapi
from product.direct.connections.services import disconnect_expired_subscription_connections
from product.direct.constants import ORPHAN_MEDIA_GRACE_MINUTES


class Command(BaseCommand):
    help = (
        "عملیات شبانه یکپارچه وین دایرکت (مناسب کرون ساعت ۲۳:۵۵):\n"
        "1) قطع اتصال و حذف پیج‌های اشتراک منقضی‌شده از BoxAPI\n"
        "2) کاهش سقف پیج (page_limit) به اندازه پیج‌های متصل واقعی\n"
        "3) تبدیل فایل‌های در انتظار بالای ۳۰ دقیقه به یتیم و حذف از BoxAPI و دیتابیس"
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="اجرای آزمایشی بدون ایجاد هیچ تغییری در BoxAPI یا دیتابیس.",
        )
        parser.add_argument(
            "--minutes",
            type=int,
            default=ORPHAN_MEDIA_GRACE_MINUTES,
            help=f"مهلت ایمنی فایل‌های در انتظار به دقیقه (پیش‌فرض: {ORPHAN_MEDIA_GRACE_MINUTES}).",
        )
        parser.add_argument(
            "--skip-expired-pages",
            action="store_true",
            help="رد شدن از مرحله قطع پیج‌های اشتراک منقضی‌شده.",
        )
        parser.add_argument(
            "--skip-page-limit",
            action="store_true",
            help="رد شدن از مرحله کاهش سقف پیج BoxAPI.",
        )
        parser.add_argument(
            "--skip-files",
            action="store_true",
            help="رد شدن از مرحله پاک‌سازی فایل‌های یتیم.",
        )
        parser.add_argument(
            "--quiet-if-empty",
            action="store_true",
            help="در حالت کرون دوره‌ای روزانه، اگر پیج منقضی‌شده‌ای نباشد هیچ لاگی چاپ نمی‌کند.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        minutes = options["minutes"]
        stamp = timezone.localtime(timezone.now()).strftime("%Y-%m-%d %H:%M:%S")
        mode_tag = " [DRY-RUN]" if dry_run else ""

        quiet_reclaim_only = (
            options.get("quiet_if_empty")
            and not options["skip_expired_pages"]
            and options["skip_page_limit"]
            and options["skip_files"]
        )

        if quiet_reclaim_only:
            exp_res = disconnect_expired_subscription_connections(dry_run=dry_run)
            if not exp_res.get("expired_pages"):
                return
            self.stdout.write(
                f"[WinDirect Reclaim{mode_tag} | {stamp}] "
                f"منقضی‌شده: {exp_res['expired_pages']} | "
                f"قطع‌شده: {exp_res['disconnected']} | "
                f"خطای سرور ابری: {exp_res['failed_remote']} | "
                f"پیج‌ها: {', '.join('@' + u for u in exp_res['usernames'])}"
            )
            return

        self.stdout.write(f"================ WinDirect Nightly Maintenance{mode_tag} | {stamp} ================")

        # مرحله ۱: قطع پیج‌های اشتراک منقضی‌شده از BoxAPI (با حفظ قوانین کاربر)
        if not options["skip_expired_pages"]:
            exp_res = disconnect_expired_subscription_connections(dry_run=dry_run)
            self.stdout.write(
                f"[1/3 پیج‌های منقضی‌شده] بررسی‌شده: {exp_res['checked_pages']} | "
                f"منقضی‌شده: {exp_res['expired_pages']} | "
                f"قطع‌شده: {exp_res['disconnected']} | "
                f"خطای سرور ابری: {exp_res['failed_remote']}"
            )
            if exp_res["usernames"]:
                self.stdout.write(f"     پیج‌ها: {', '.join('@' + u for u in exp_res['usernames'])}")

        # مرحله ۲: کاهش سقف پیج BoxAPI به اندازه پیج‌های متصل واقعی
        if not options["skip_page_limit"]:
            if not getattr(settings, "BOXAPI_WALLET_TOKEN", "").strip():
                self.stdout.write(
                    self.style.WARNING("[2/3 سقف پیج] رد شد: متغیر BOXAPI_WALLET_TOKEN تنظیم نشده است.")
                )
            else:
                limit_res = boxapi.sync_page_limit_to_used(dry_run=dry_run)
                if not limit_res.get("ok"):
                    self.stderr.write(
                        self.style.ERROR(
                            f"[2/3 سقف پیج] خطا: {limit_res.get('code')} — {limit_res.get('message')}"
                        )
                    )
                else:
                    saved = limit_res["excess"] * limit_res["daily_unit_price"]
                    self.stdout.write(
                        f"[2/3 سقف پیج] قبل: {limit_res['previous_limit']} | "
                        f"متصل: {limit_res['pages_used']} | "
                        f"جایگاه خالی: {limit_res['excess']} | "
                        f"کاهش‌یافته: {limit_res['decreased']} | "
                        f"سقف جدید: {limit_res['new_limit']} | "
                        f"صرفه‌جویی روزانه: {saved:,} تومان"
                    )
                    # محافظت در برابر غیرفعال‌سازی خودکار پیج‌های فعال توسط BoxAPI هنگام کاهش سقف پیج
                    if not dry_run and int(limit_res.get("decreased") or 0) > 0:
                        from product.direct.connections.models import InstagramConnection

                        active_conns = list(
                            InstagramConnection.objects.filter(status=InstagramConnection.Status.CONNECTED)
                            .exclude(instagram_user_id__isnull=True)
                            .exclude(instagram_user_id="")
                        )
                        reactivated = 0
                        reactivate_failed = 0
                        for conn in active_conns:
                            if conn.instagram_user_id.startswith("sim_"):
                                continue
                            if boxapi.set_account_active(conn.instagram_user_id, True):
                                reactivated += 1
                            else:
                                reactivate_failed += 1
                        self.stdout.write(
                            f"     [تضمین فعال‌ماندن پیج‌ها] فعال‌سازی مجدد در BoxAPI: {reactivated} پیج"
                            + (f" | ناموفق: {reactivate_failed}" if reactivate_failed else "")
                        )

        # مرحله ۳: تبدیل فایل‌های در انتظار (>30 دقیقه) به یتیم و حذف از BoxAPI و دیتابیس
        if not options["skip_files"]:
            media_res = cleanup_orphan_media_uploads(grace_minutes=minutes, dry_run=dry_run)
            freed_mb = media_res["freed_bytes"] / (1024 * 1024)
            self.stdout.write(
                f"[3/3 فایل‌های یتیم] تبدیل به یتیم (>{minutes}د): {media_res['marked_orphan']} | "
                f"بررسی‌شده: {media_res['checked']} | "
                f"حذف‌شده: {media_res['deleted']} | "
                f"ناموفق: {media_res['failed']} | "
                f"فضای آزادشده: {freed_mb:.2f} MB"
            )

        self.stdout.write(self.style.SUCCESS("================ پایان عملیات شبانه وین دایرکت ================"))
