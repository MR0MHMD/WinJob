"""دستور مدیریتی پاک‌سازی فایل‌های آپلودشده در فضای ابری BoxAPI (کامل یا فقط فایل‌های یتیم)."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from product.direct.automations.models import MediaUpload
from product.direct.automations.services_media import cleanup_orphan_media_uploads
from product.direct.common import boxapi
from product.direct.constants import ORPHAN_MEDIA_GRACE_MINUTES


def _extract_upload_items(payload: Any) -> list[dict[str, Any]]:
    """ساختارهای مختلف پاسخ صفحه‌بندی‌شدهٔ GET /service/uploads را به‌صورت ایمن استخراج می‌کند."""
    if not isinstance(payload, dict):
        return []
    data = payload.get("data")
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        for key in ("items", "files", "uploads", "data"):
            val = data.get(key)
            if isinstance(val, list):
                return [item for item in val if isinstance(item, dict)]
    for key in ("items", "files", "uploads"):
        val = payload.get(key)
        if isinstance(val, list):
            return [item for item in val if isinstance(item, dict)]
    return []


def _extract_last_page(payload: Any) -> int:
    if not isinstance(payload, dict):
        return 1
    pagination = payload.get("pagination") or (payload.get("data") or {} if isinstance(payload.get("data"), dict) else {})
    if isinstance(pagination, dict):
        for key in ("last_page", "total_pages", "pages"):
            raw = pagination.get(key)
            if raw:
                try:
                    return max(1, int(raw))
                except (TypeError, ValueError):
                    pass
    return 1


def _extract_file_id(item: dict[str, Any]) -> str:
    for key in ("id", "uuid", "file_id"):
        val = item.get(key)
        if val:
            return str(val).strip()
    return ""


def _collect_all_remote_files(max_pages: int = 200) -> list[dict[str, Any]]:
    """تمام فایل‌های موجود در فضای ابری BoxAPI را صفحه‌به‌صفحه جمع‌آوری می‌کند."""
    collected: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    page = 1
    while page <= max_pages:
        resp = boxapi.list_files(page=page)
        if not resp or not resp.get("success", True):
            break
        items = _extract_upload_items(resp)
        if not items:
            break
        added_this_page = 0
        for item in items:
            fid = _extract_file_id(item)
            if fid and fid not in seen_ids:
                seen_ids.add(fid)
                collected.append(item)
                added_this_page += 1
        last_page = _extract_last_page(resp)
        if page >= last_page or added_this_page == 0:
            break
        page += 1
    return collected


class Command(BaseCommand):
    help = "پاک‌سازی فایل‌های آپلودشده در فضای ابری BoxAPI (پاک‌سازی کامل یا فقط فایل‌های یتیم)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--all",
            action="store_true",
            dest="delete_all",
            help="حذف تمام فایل‌های موجود در فضای ابری BoxAPI (مناسب پاک‌سازی قبل از پروداکشن).",
        )
        parser.add_argument(
            "--orphans-only",
            action="store_true",
            help="تبدیل فایل‌های در انتظار قدیمی به یتیم و حذف همه فایل‌های یتیم از فضای ابری و دیتابیس.",
        )
        parser.add_argument(
            "--minutes",
            type=int,
            default=ORPHAN_MEDIA_GRACE_MINUTES,
            help=f"مهلت ایمنی به دقیقه برای فایل‌های در انتظار در حالت --orphans-only (پیش‌فرض: {ORPHAN_MEDIA_GRACE_MINUTES}).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="فقط گزارش فایل‌های قابل حذف را نمایش می‌دهد و هیچ فایلی پاک نمی‌کند.",
        )
        parser.add_argument(
            "--yes",
            action="store_true",
            help="تأیید خودکار بدون نمایش سوال تعاملی.",
        )
        parser.add_argument(
            "--sync-db",
            action="store_true",
            help="در حالت --all، رکوردهای MediaUpload متناظر در دیتابیس را نیز حذف می‌کند.",
        )

    def _print_usage(self, label: str):
        usage = boxapi.get_storage_usage()
        if not usage:
            self.stdout.write(f"[{label}] اطلاعات مصرف فضای ذخیره‌سازی دریافت نشد.")
            return
        data = usage.get("data") if isinstance(usage.get("data"), dict) else usage
        self.stdout.write(f"[{label}] وضعیت فضای ذخیره‌سازی BoxAPI: {data}")

    def handle(self, *args, **options):
        delete_all = options["delete_all"]
        orphans_only = options["orphans_only"]
        dry_run = options["dry_run"]
        auto_yes = options["yes"]
        sync_db = options["sync_db"]
        minutes = options["minutes"]

        if not delete_all and not orphans_only:
            delete_all = True
            if not dry_run:
                self.stdout.write(
                    self.style.WARNING(
                        "حالت پیش‌فرض --all انتخاب شد. برای مشاهدهٔ بدون حذف می‌توانید --dry-run بدهید."
                    )
                )

        if delete_all and orphans_only:
            raise CommandError("نمی‌توانید --all و --orphans-only را هم‌زمان استفاده کنید.")

        self._print_usage("قبل از عملیات")

        if orphans_only:
            res = cleanup_orphan_media_uploads(grace_minutes=minutes, dry_run=dry_run)
            freed_mb = res["freed_bytes"] / (1024 * 1024)
            if dry_run:
                self.stdout.write(
                    self.style.WARNING(
                        f"[DRY-RUN] تعداد {res['checked']} فایل یتیم ({res['marked_orphan']} در انتظار بالای {minutes} دقیقه · {freed_mb:.2f} MB) شناسایی شد."
                    )
                )
            else:
                self.stdout.write(
                    self.style.SUCCESS(
                        f"پاک‌سازی فایل‌های یتیم انجام شد: {res['marked_orphan']} تبدیل به یتیم، "
                        f"{res['deleted']} حذف موفق، {res['failed']} ناموفق، فضای آزادشده: {freed_mb:.2f} MB"
                    )
                )
            self._print_usage("بعد از عملیات")
            return

        remote_files = _collect_all_remote_files()
        total = len(remote_files)
        if total == 0:
            self.stdout.write(self.style.SUCCESS("هیچ فایلی در فضای ابری BoxAPI یافت نشد."))
            return

        self.stdout.write(f"تعداد کل فایل‌های موجود در BoxAPI: {total}")
        if dry_run:
            for idx, item in enumerate(remote_files, start=1):
                fid = _extract_file_id(item)
                name = item.get("file_name") or item.get("name") or item.get("path") or "—"
                self.stdout.write(f"  [{idx}/{total}] {fid} | {name}")
            self.stdout.write(self.style.WARNING("[DRY-RUN] هیچ فایلی حذف نشد."))
            return

        if not auto_yes:
            confirm = input(f"آیا مطمئن هستید که همه {total} فایل از BoxAPI حذف شوند؟ [y/N]: ").strip().lower()
            if confirm not in ("y", "yes"):
                self.stdout.write(self.style.WARNING("عملیات توسط کاربر لغو شد."))
                return

        deleted_ids: list[str] = []
        failed = 0
        for idx, item in enumerate(remote_files, start=1):
            fid = _extract_file_id(item)
            if boxapi.delete_file(fid):
                deleted_ids.append(fid)
                self.stdout.write(f"  [{idx}/{total}] حذف شد: {fid}")
            else:
                failed += 1
                self.stdout.write(self.style.ERROR(f"  [{idx}/{total}] خطا در حذف: {fid}"))

        if sync_db and deleted_ids:
            removed_db, _ = MediaUpload.objects.filter(boxapi_file_id__in=deleted_ids).delete()
            self.stdout.write(f"تعداد {removed_db} رکورد MediaUpload از دیتابیس حذف شد.")

        self.stdout.write(
            self.style.SUCCESS(
                f"پایان پاک‌سازی: {len(deleted_ids)} فایل با موفقیت حذف شد، {failed} ناموفق."
            )
        )
        self._print_usage("بعد از عملیات")
