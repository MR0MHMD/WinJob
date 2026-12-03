"""خروجی اکسل حرفه‌ای و دو‌شیتی (.xlsx) از پاسخ‌نامه‌های فرم با تجمیع هوشمند ستون‌ها، تاریخ شمسی و آمار زنده."""

from __future__ import annotations

import math
from collections import Counter
from io import BytesIO

import jdatetime
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from product.direct.subscriptions.services import as_datetime
from .models import ConversationForm, FormQuestion, FormSubmission
from .forms_queries import _submissions

_ARABIC_TO_PERSIAN = str.maketrans({"ي": "ی", "ك": "ک", "ة": "ه", "\u200c": " "})

_KIND_LABELS = {
    FormQuestion.Kind.TEXT: "متن آزاد",
    FormQuestion.Kind.NUMBER: "عدد",
    FormQuestion.Kind.EMAIL: "ایمیل",
    FormQuestion.Kind.PHONE: "شماره تماس",
    FormQuestion.Kind.CHOICE: "انتخابی",
}


def _fmt_jalali(value) -> str:
    if not value:
        return "—"
    dt = as_datetime(value)
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return jdatetime.datetime.fromgregorian(datetime=timezone.localtime(dt)).strftime("%Y/%m/%d  %H:%M")


def _clean_str(val) -> str:
    return ILLEGAL_CHARACTERS_RE.sub("", str(val if val is not None else ""))


def _norm_prompt(prompt: str) -> str:
    cleaned = _clean_str(prompt).translate(_ARABIC_TO_PERSIAN)
    return " ".join(cleaned.strip().split())


def _parse_numeric(val: str):
    """اگر مقدار عددی معتبر باشد (برای فیلدهای نوع عدد) آن را به int/float تبدیل می‌کند."""
    s = _clean_str(val).strip()
    if not s:
        return None
    persian_digits = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    s = s.translate(persian_digits).replace(",", "").replace("٬", "")
    try:
        if "." in s:
            return float(s)
        return int(s)
    except ValueError:
        return None


def _build_unified_columns(
    form: ConversationForm, items: list[FormSubmission]
) -> list[dict]:
    """
    ستون‌های سؤال‌ها را بر اساس متن نرمال‌شدهٔ سؤال (و نه شناسهٔ موقت دیتابیس) یکتا و مرتب می‌کند.
    بدین ترتیب حتی اگر فرم چندین بار ویرایش و ذخیره شده باشد، پاسخ‌های همهٔ کاربران
    دقیقاً زیر یک ستون مشترک قرار می‌گیرند و هرگز ستون‌های تکراری ایجاد نمی‌شود.
    """
    columns_map: dict[tuple[str, int], dict] = {}

    # ۱) ابتدا ترتیب سؤال‌های فعلی فرم را به عنوان ترتیب اصلی ستون‌ها ثبت می‌کنیم
    current_seen: Counter[str] = Counter()
    for q in form.questions.order_by("position", "pk"):
        norm = _norm_prompt(q.prompt) or f"سؤال {q.position}"
        occ = current_seen[norm]
        current_seen[norm] += 1
        key = (norm, occ)
        columns_map[key] = {
            "key": key,
            "label": _clean_str(q.prompt).strip() or f"سؤال {q.position}",
            "kind": q.kind,
            "is_archived": False,
        }

    # ۲) سپس هر سؤال قدیمی/حذف‌شده‌ای که فقط در پاسخ‌نامه‌های قبلی بوده را در انتها اضافه می‌کنیم
    for item in items:
        sub_seen: Counter[str] = Counter()
        for idx, q in enumerate((item.schema or {}).get("questions", []), start=1):
            raw_prompt = str(q.get("prompt") or "").strip()
            norm = _norm_prompt(raw_prompt) or f"سؤال {idx}"
            occ = sub_seen[norm]
            sub_seen[norm] += 1
            key = (norm, occ)
            if key not in columns_map:
                columns_map[key] = {
                    "key": key,
                    "label": f"{_clean_str(raw_prompt) or f'سؤال {idx}'} (آرشیو)",
                    "kind": str(q.get("kind") or FormQuestion.Kind.TEXT),
                    "is_archived": True,
                }

    return list(columns_map.values())


def _extract_item_answers(item: FormSubmission) -> dict[tuple[str, int], str]:
    """پاسخ‌های یک submission را به کلیدهای نرمال‌شدهٔ ستون‌ها نگاشت می‌کند."""
    mapped: dict[tuple[str, int], str] = {}
    seen: Counter[str] = Counter()
    questions = (item.schema or {}).get("questions", [])
    answers = item.answers or []
    for idx, q in enumerate(questions):
        raw_prompt = str(q.get("prompt") or "").strip()
        norm = _norm_prompt(raw_prompt) or f"سؤال {idx + 1}"
        occ = seen[norm]
        seen[norm] += 1
        if idx < len(answers):
            val = answers[idx]
            if val is not None and str(val).strip() != "":
                mapped[(norm, occ)] = _clean_str(val).strip()
    return mapped


@login_required(login_url="accounts:login")
def export_submissions(request, pk):
    """خروجی اکسل دو‌شیتی و مدیریتی (RTL، تجمیع هوشمند ستون‌ها، فرمول آمار زنده و آماده چاپ)."""
    form, items_qs, _ = _submissions(request, pk)
    items = list(items_qs.order_by("pk"))
    columns = _build_unified_columns(form, items)

    total_cnt = len(items)
    completed_cnt = sum(1 for i in items if i.status == FormSubmission.Status.COMPLETED)
    active_cnt = sum(1 for i in items if i.status == FormSubmission.Status.ACTIVE)
    cancelled_cnt = sum(1 for i in items if i.status == FormSubmission.Status.CANCELLED)
    completion_pct = round((completed_cnt / total_cnt) * 100, 1) if total_cnt else 0.0
    now_j = _fmt_jalali(timezone.now())

    wb = Workbook()

    # =========================================================================
    # استایل‌های مشترک
    # =========================================================================
    border_color = "DFD9F0"
    header_border_color = "4B32C3"
    thin_side = Side(style="thin", color=border_color)
    med_bottom = Side(style="medium", color="5B3FE0")
    border_cell = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    border_header = Border(
        left=Side(style="thin", color=header_border_color),
        right=Side(style="thin", color=header_border_color),
        top=Side(style="thin", color=header_border_color),
        bottom=med_bottom,
    )
    border_total = Border(
        left=thin_side,
        right=thin_side,
        top=Side(style="medium", color="5B3FE0"),
        bottom=Side(style="double", color="5B3FE0"),
    )

    fill_title = PatternFill("solid", fgColor="1E1636")
    fill_subtitle = PatternFill("solid", fgColor="F2EEFC")
    fill_header = PatternFill("solid", fgColor="5B3FE0")
    fill_header_archive = PatternFill("solid", fgColor="64748B")
    fill_zebra = PatternFill("solid", fgColor="F9F8FE")
    fill_white = PatternFill("solid", fgColor="FFFFFF")
    fill_total = PatternFill("solid", fgColor="EDE9FE")

    font_title = Font(name="Tahoma", size=13, bold=True, color="FFFFFF")
    font_subtitle = Font(name="Tahoma", size=9.5, bold=True, color="3B2A6D")
    font_header = Font(name="Tahoma", size=10, bold=True, color="FFFFFF")
    font_body = Font(name="Tahoma", size=10, color="1E1B2E")
    font_muted = Font(name="Tahoma", size=10, color="94A3B8")
    font_bold = Font(name="Tahoma", size=10, bold=True, color="2B1E4A")

    status_styles = {
        FormSubmission.Status.COMPLETED: (
            PatternFill("solid", fgColor="DCFCE7"),
            Font(name="Tahoma", size=9.5, bold=True, color="166534"),
        ),
        FormSubmission.Status.ACTIVE: (
            PatternFill("solid", fgColor="FEF3C7"),
            Font(name="Tahoma", size=9.5, bold=True, color="92400E"),
        ),
        FormSubmission.Status.CANCELLED: (
            PatternFill("solid", fgColor="FEE2E2"),
            Font(name="Tahoma", size=9.5, bold=True, color="991B1B"),
        ),
    }

    # =========================================================================
    # شیت ۱: پاسخ‌های فرم
    # =========================================================================
    ws = wb.active
    ws.title = "پاسخ‌های فرم"
    ws.views.sheetView[0].rightToLeft = True
    ws.views.sheetView[0].showGridLines = True

    fixed_headers = [
        "ردیف",
        "شناسه ثبت",
        "شناسه مخاطب",
        "وضعیت",
        "تاریخ شروع",
        "تاریخ تکمیل",
    ]
    headers = [*fixed_headers, *[col["label"] for col in columns]]
    col_count = len(headers)
    last_col_letter = get_column_letter(col_count)

    # ردیف ۱: بنر عنوان
    ws.merge_cells(f"A1:{last_col_letter}1")
    c_title = ws["A1"]
    c_title.value = _clean_str(f"گزارش پاسخ‌های فرم «{form.name}»   |   پیج @{form.connection.username}")
    c_title.font = font_title
    c_title.fill = fill_title
    c_title.alignment = Alignment(horizontal="right", vertical="center", indent=1)
    ws.row_dimensions[1].height = 38

    # ردیف ۲: نوار خلاصه آماری
    ws.merge_cells(f"A2:{last_col_letter}2")
    c_sum = ws["A2"]
    c_sum.value = _clean_str(
        f"تاریخ گزارش: {now_j}   •   کل ثبت‌ها: {total_cnt}   •   "
        f"تکمیل‌شده: {completed_cnt} ({completion_pct}%)   •   "
        f"در حال تکمیل: {active_cnt}   •   لغوشده: {cancelled_cnt}"
    )
    c_sum.font = font_subtitle
    c_sum.fill = fill_subtitle
    c_sum.alignment = Alignment(horizontal="right", vertical="center", indent=1)
    ws.row_dimensions[2].height = 26

    # ردیف ۳: فاصله‌گذار ظریف
    ws.row_dimensions[3].height = 8

    # ردیف ۴: سرستون‌ها
    header_row = 4
    ws.row_dimensions[header_row].height = 32
    col_widths = [max(len(h), 10) for h in headers]

    for col_idx, text in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=col_idx, value=_clean_str(text))
        cell.data_type = "s"
        cell.font = font_header
        is_archived = col_idx > len(fixed_headers) and columns[col_idx - len(fixed_headers) - 1]["is_archived"]
        cell.fill = fill_header_archive if is_archived else fill_header
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border_header

    ws.freeze_panes = "E5"

    # آمار پرشدن هر ستون برای شیت ۲
    answered_counts = [0] * len(columns)
    choice_counters: list[Counter[str]] = [Counter() for _ in columns]

    # ردیف‌های داده (از ردیف ۵)
    data_start_row = 5
    for idx, item in enumerate(items, start=1):
        row_num = data_start_row + idx - 1
        row_fill = fill_zebra if idx % 2 == 0 else fill_white
        answers_map = _extract_item_answers(item)

        fixed_vals = [
            idx,
            f"#{item.pk}",
            _clean_str(item.sender_id or "—"),
            item.get_status_display(),
            _fmt_jalali(item.created_at),
            _fmt_jalali(item.completed_at),
        ]

        max_lines = 1
        # نوشتن ستون‌های ثابت
        for col_idx, val in enumerate(fixed_vals, start=1):
            cell = ws.cell(row=row_num, column=col_idx)
            if col_idx == 1:
                cell.value = val
                cell.number_format = "0"
            else:
                cell.value = _clean_str(val)
                cell.data_type = "s"
                if col_idx == 3:
                    cell.number_format = "@"

            cell.border = border_cell
            if col_idx == 4 and item.status in status_styles:
                s_fill, s_font = status_styles[item.status]
                cell.fill = s_fill
                cell.font = s_font
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.fill = row_fill
                cell.font = font_muted if str(val) == "—" else font_body
                cell.alignment = Alignment(
                    horizontal="center" if col_idx in (1, 2, 3, 5, 6) else "right",
                    vertical="center",
                    wrap_text=True,
                )

            val_len = len(str(val))
            if val_len > col_widths[col_idx - 1]:
                col_widths[col_idx - 1] = val_len

        # نوشتن ستون‌های سؤال‌ها
        for q_idx, col_meta in enumerate(columns):
            col_idx = len(fixed_headers) + q_idx + 1
            raw_ans = answers_map.get(col_meta["key"])
            cell = ws.cell(row=row_num, column=col_idx)
            cell.border = border_cell
            cell.fill = row_fill

            if raw_ans is None:
                cell.value = "—"
                cell.data_type = "s"
                cell.font = font_muted
                cell.alignment = Alignment(horizontal="center", vertical="center")
                continue

            answered_counts[q_idx] += 1
            if col_meta["kind"] == FormQuestion.Kind.CHOICE:
                choice_counters[q_idx][raw_ans] += 1

            num_val = _parse_numeric(raw_ans) if col_meta["kind"] == FormQuestion.Kind.NUMBER else None
            if num_val is not None:
                cell.value = num_val
                cell.number_format = "#,##0.##" if isinstance(num_val, float) else "#,##0"
                cell.font = font_body
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.value = raw_ans
                cell.data_type = "s"
                if col_meta["kind"] == FormQuestion.Kind.PHONE:
                    cell.number_format = "@"
                cell.font = font_body
                cell.alignment = Alignment(
                    horizontal="center" if col_meta["kind"] in (FormQuestion.Kind.PHONE, FormQuestion.Kind.EMAIL) else "right",
                    vertical="center",
                    wrap_text=True,
                )

            val_len = len(raw_ans)
            if val_len > col_widths[col_idx - 1]:
                col_widths[col_idx - 1] = val_len
            est_lines = max(raw_ans.count("\n") + 1, math.ceil(val_len / 34))
            if est_lines > max_lines:
                max_lines = est_lines

        ws.row_dimensions[row_num].height = max(25, min(max_lines * 18 + 8, 96))

    data_end_row = data_start_row + total_cnt - 1
    if total_cnt > 0:
        ws.auto_filter.ref = f"A{header_row}:{last_col_letter}{data_end_row}"
        total_row = data_end_row + 1
        ws.row_dimensions[total_row].height = 28
        for col_idx in range(1, col_count + 1):
            c = ws.cell(row=total_row, column=col_idx)
            c.fill = fill_total
            c.border = border_total
            c.font = font_bold
            if col_idx == 1:
                c.value = "مجموع"
                c.alignment = Alignment(horizontal="center", vertical="center")
            elif col_idx == 2:
                c.value = f"=COUNTA(B{data_start_row}:B{data_end_row})"
                c.number_format = '#,##0" ثبت"'
                c.alignment = Alignment(horizontal="center", vertical="center")
            elif col_idx > len(fixed_headers):
                letter = get_column_letter(col_idx)
                c.value = f'=COUNTIF({letter}{data_start_row}:{letter}{data_end_row},"<>—")'
                c.number_format = '#,##0" پاسخ"'
                c.alignment = Alignment(horizontal="center", vertical="center")
    else:
        ws.auto_filter.ref = f"A{header_row}:{last_col_letter}{header_row}"
        ws.merge_cells(f"A5:{last_col_letter}5")
        c_empty = ws["A5"]
        c_empty.value = "هنوز پاسخی برای این فرم ثبت نشده است."
        c_empty.font = font_muted
        c_empty.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[5].height = 34

    # تنظیم عرض هوشمند ستون‌ها
    fixed_widths = {1: 9, 2: 12, 3: 22, 4: 16, 5: 19, 6: 19}
    for col_idx, w in enumerate(col_widths, start=1):
        letter = get_column_letter(col_idx)
        if col_idx in fixed_widths:
            ws.column_dimensions[letter].width = fixed_widths[col_idx]
        else:
            ws.column_dimensions[letter].width = min(max(w + 7, 20), 42)

    # تنظیمات چاپ حرفه‌ای شیت ۱
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "1:4"

    # =========================================================================
    # شیت ۲: خلاصه و آمار
    # =========================================================================
    ws_stat = wb.create_sheet(title="خلاصه و آمار")
    ws_stat.views.sheetView[0].rightToLeft = True
    ws_stat.views.sheetView[0].showGridLines = True

    ws_stat.merge_cells("A1:E1")
    s_title = ws_stat["A1"]
    s_title.value = _clean_str(f"خلاصه مدیریتی و آمار فرم «{form.name}»")
    s_title.font = font_title
    s_title.fill = fill_title
    s_title.alignment = Alignment(horizontal="right", vertical="center", indent=1)
    ws_stat.row_dimensions[1].height = 36

    ws_stat.merge_cells("A2:E2")
    s_sub = ws_stat["A2"]
    s_sub.value = _clean_str(f"پیج @{form.connection.username}   •   تاریخ تهیه گزارش: {now_j}")
    s_sub.font = font_subtitle
    s_sub.fill = fill_subtitle
    s_sub.alignment = Alignment(horizontal="right", vertical="center", indent=1)
    ws_stat.row_dimensions[2].height = 24
    ws_stat.row_dimensions[3].height = 10

    # جدول KPI زنده با فرمول ارجاع به شیت اول
    kpi_headers = ["شاخص", "مقدار", "توضیح"]
    ws_stat.row_dimensions[4].height = 28
    for c_idx, h in enumerate(kpi_headers, start=1):
        cell = ws_stat.cell(row=4, column=c_idx, value=h)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border_header

    sheet1_ref = "'پاسخ‌های فرم'"
    if total_cnt > 0:
        d_range = f"{sheet1_ref}!D{data_start_row}:D{data_end_row}"
        b_range = f"{sheet1_ref}!B{data_start_row}:B{data_end_row}"
        kpi_rows = [
            ("کل ثبت‌نام‌ها / پاسخ‌نامه‌ها", f"=COUNTA({b_range})", "#,##0", "مجموع رکوردهای موجود در شیت پاسخ‌ها"),
            ("تکمیل‌شده", f'=COUNTIF({d_range},"تکمیل‌شده")', "#,##0", "فرم‌هایی که تا آخرین سؤال کامل شده‌اند"),
            ("در حال تکمیل", f'=COUNTIF({d_range},"در حال تکمیل")', "#,##0", "پاسخ‌نامه‌های نیمه‌کاره فعال"),
            ("لغوشده", f'=COUNTIF({d_range},"لغوشده")', "#,##0", "کاربرانی که از فرم انصراف داده‌اند"),
            ("نرخ تکمیل فرم", "=IF(B5>0,B6/B5,0)", "0.0%", "نسبت پاسخ‌نامه‌های تکمیل‌شده به کل ثبت‌ها"),
        ]
    else:
        kpi_rows = [
            ("کل ثبت‌نام‌ها / پاسخ‌نامه‌ها", 0, "#,##0", "هنوز رکوردی ثبت نشده است"),
            ("تکمیل‌شده", 0, "#,##0", "فرم‌هایی که تا آخرین سؤال کامل شده‌اند"),
            ("در حال تکمیل", 0, "#,##0", "پاسخ‌نامه‌های نیمه‌کاره فعال"),
            ("لغوشده", 0, "#,##0", "کاربرانی که از فرم انصراف داده‌اند"),
            ("نرخ تکمیل فرم", 0, "0.0%", "نسبت پاسخ‌نامه‌های تکمیل‌شده به کل ثبت‌ها"),
        ]

    for idx, (label, formula_or_val, num_fmt, desc) in enumerate(kpi_rows, start=5):
        ws_stat.row_dimensions[idx].height = 24
        fill_r = fill_zebra if idx % 2 == 0 else fill_white
        c1 = ws_stat.cell(row=idx, column=1, value=label)
        c2 = ws_stat.cell(row=idx, column=2, value=formula_or_val)
        c3 = ws_stat.cell(row=idx, column=3, value=desc)
        c1.font = font_bold
        c2.font = font_bold
        c2.number_format = num_fmt
        c3.font = font_body
        c1.alignment = Alignment(horizontal="right", vertical="center")
        c2.alignment = Alignment(horizontal="center", vertical="center")
        c3.alignment = Alignment(horizontal="right", vertical="center")
        for c in (c1, c2, c3):
            c.fill = fill_r
            c.border = border_cell

    # جدول تفکیک سؤال‌ها و نرخ پاسخ‌دهی
    q_table_start = 12
    ws_stat.row_dimensions[11].height = 12
    ws_stat.row_dimensions[q_table_start].height = 28
    q_headers = ["ردیف", "متن سؤال", "نوع فیلد", "تعداد پاسخ", "نرخ پاسخ‌دهی / پرتکرارترین گزینه"]
    for c_idx, h in enumerate(q_headers, start=1):
        cell = ws_stat.cell(row=q_table_start, column=c_idx, value=h)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border_header

    for q_idx, col_meta in enumerate(columns, start=1):
        r_num = q_table_start + q_idx
        ws_stat.row_dimensions[r_num].height = 24
        fill_r = fill_zebra if q_idx % 2 == 0 else fill_white
        ans_cnt = answered_counts[q_idx - 1]
        fill_rate = round((ans_cnt / total_cnt) * 100, 1) if total_cnt else 0.0
        extra = f"{fill_rate}%"
        if col_meta["kind"] == FormQuestion.Kind.CHOICE and choice_counters[q_idx - 1]:
            top_opt, top_cnt = choice_counters[q_idx - 1].most_common(1)[0]
            extra = f"{fill_rate}%  |  پرتکرارترین: {top_opt} ({top_cnt})"

        row_vals = [
            q_idx,
            col_meta["label"],
            _KIND_LABELS.get(col_meta["kind"], col_meta["kind"]),
            ans_cnt,
            extra,
        ]
        for c_idx, val in enumerate(row_vals, start=1):
            c = ws_stat.cell(row=r_num, column=c_idx, value=val)
            c.fill = fill_r
            c.border = border_cell
            c.font = font_body
            if c_idx in (1, 4):
                c.number_format = "#,##0"
                c.alignment = Alignment(horizontal="center", vertical="center")
            elif c_idx == 3:
                c.alignment = Alignment(horizontal="center", vertical="center")
            else:
                c.alignment = Alignment(horizontal="right", vertical="center", wrap_text=True)

    ws_stat.column_dimensions["A"].width = 28
    ws_stat.column_dimensions["B"].width = 40
    ws_stat.column_dimensions["C"].width = 34
    ws_stat.column_dimensions["D"].width = 16
    ws_stat.column_dimensions["E"].width = 36

    ws_stat.page_setup.orientation = ws_stat.ORIENTATION_LANDSCAPE
    ws_stat.sheet_properties.pageSetUpPr.fitToPage = True
    ws_stat.page_setup.fitToWidth = 1
    ws_stat.page_setup.fitToHeight = 0

    output = BytesIO()
    wb.save(output)
    response = HttpResponse(
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="windirect-form-{form.pk}.xlsx"'
    response["Cache-Control"] = "private, no-store"
    return response
