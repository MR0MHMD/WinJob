"""دستور شبانه همگام‌سازی سقف پیج BoxAPI با تعداد پیج‌های متصل واقعی (کاهش جایگاه‌های خالی)."""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from product.direct.common import boxapi


class Command(BaseCommand):
    help = (
        "سقف پیج پلن سازمانی BoxAPI را با تعداد پیج‌های استفاده‌شده همگام‌سازی می‌کند "
        "(مناسب اجرای شبانه ساعت ۲۳:۵۰ برای جلوگیری از هزینه جایگاه خالی)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--status",
            action="store_true",
            help="فقط وضعیت فعلی سقف پیج، پیج‌های متصل، قیمت روزانه و موجودی کیف پول را نمایش می‌دهد.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="میزان کاهش قابل انجام را نمایش می‌دهد بدون ارسال درخواست کاهش.",
        )

    def handle(self, *args, **options):
        if options["status"]:
            res = boxapi.get_page_limit()
            if not res.get("ok"):
                raise CommandError(f"خطا در دریافت وضعیت سقف پیج: {res.get('code')} — {res.get('message')}")
            d = res.get("data") or {}
            page_limit = int(d.get("page_limit") or 0)
            pages_used = int(d.get("pages_used") or 0)
            excess = max(0, page_limit - pages_used)
            self.stdout.write(
                f"سقف فعلی: {page_limit} | پیج‌های متصل: {pages_used} | جایگاه خالی: {excess}\n"
                f"نرخ روزانه هر پیج: {int(d.get('daily_unit_price') or 0):,} تومان | "
                f"هزینه روزانه کل: {int(d.get('daily_total') or 0):,} تومان | "
                f"موجودی کیف پول: {int(d.get('balance') or 0):,} تومان"
            )
            return

        dry_run = options["dry_run"]
        res = boxapi.sync_page_limit_to_used(dry_run=dry_run)
        if not res.get("ok"):
            raise CommandError(f"خطا در همگام‌سازی سقف پیج: {res.get('code')} — {res.get('message')}")

        if res["excess"] == 0:
            self.stdout.write(
                self.style.SUCCESS(
                    f"سقف پیج ({res['previous_limit']}) دقیقاً برابر پیج‌های متصل ({res['pages_used']}) است؛ نیازی به تغییر نیست."
                )
            )
            return

        if dry_run:
            saved_daily = res["excess"] * res["daily_unit_price"]
            self.stdout.write(
                self.style.WARNING(
                    f"[DRY-RUN] {res['excess']} جایگاه خالی قابل کاهش است "
                    f"({res['previous_limit']} -> {res['pages_used']}) | صرفه‌جویی روزانه از فردا: {saved_daily:,} تومان"
                )
            )
            return

        saved_daily = res["decreased"] * res["daily_unit_price"]
        self.stdout.write(
            self.style.SUCCESS(
                f"سقف پیج با موفقیت کاهش یافت: {res['previous_limit']} -> {res['new_limit']} "
                f"({res['decreased']} جایگاه خالی آزاد شد | صرفه‌جویی روزانه از فردا: {saved_daily:,} تومان)"
            )
        )
