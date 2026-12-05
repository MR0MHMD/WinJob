from collections import Counter
from io import BytesIO


def build_zire_derakhtan_workbook(agent, stats: dict, memories: list, users: list, generated_at: str, base_url: str) -> bytes:
    """
    ساخت فایل اکسل حرفه‌ای ۳ شیتی (کاملاً راست‌به‌چپ RTL با لینک‌های کلیک‌پذیر به صفحات وینجاب):
    - شیت ۱: اطلاعات کلی (آمار، تفکیک وضعیت، قالب مدیا، استان و دسته‌بندی)
    - شیت ۲: خاطرات (همراه با رنگ‌بندی امتیاز AI و لینک مستقیم صفحه جزئیات خاطره در وینجاب)
    - شیت ۳: کاربران (همراه با آمار ارسال هر کاربر و لینک مستقیم خاطرات کاربر در وینجاب)
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()

    # استایل‌های یکدست و حرفه‌ای
    title_fill = PatternFill('solid', fgColor='0F172A')
    header_fill = PatternFill('solid', fgColor='0E7490')
    subhead_fill = PatternFill('solid', fgColor='1E293B')
    zebra_fill = PatternFill('solid', fgColor='F8FAFC')
    white_fill = PatternFill('solid', fgColor='FFFFFF')

    score_high_fill = PatternFill('solid', fgColor='DCFCE7')
    score_mid_fill = PatternFill('solid', fgColor='FEF3C7')
    score_low_fill = PatternFill('solid', fgColor='FEE2E2')

    title_font = Font(name='Tahoma', size=13, bold=True, color='FFFFFF')
    header_font = Font(name='Tahoma', size=10, bold=True, color='FFFFFF')
    subhead_font = Font(name='Tahoma', size=10, bold=True, color='E2E8F0')
    body_font = Font(name='Tahoma', size=10, color='0F172A')
    bold_font = Font(name='Tahoma', size=10, bold=True, color='0F172A')
    link_font = Font(name='Tahoma', size=10, bold=True, color='0369A1', underline='single')

    thin = Side(border_style='thin', color='CBD5E1')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    align_right = Alignment(horizontal='right', vertical='center', wrap_text=True)
    align_center = Alignment(horizontal='center', vertical='center', wrap_text=True)

    base = base_url.rstrip('/')

    def style_sheet_base(ws):
        ws.sheet_view.rightToLeft = True
        ws.views.sheetView[0].showGridLines = True

    def style_header_row(ws, row_idx, col_count):
        ws.row_dimensions[row_idx].height = 28
        for c in range(1, col_count + 1):
            cell = ws.cell(row=row_idx, column=c)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = align_center
            cell.border = border

    # ==========================================================================
    # شیت ۱: اطلاعات کلی
    # ==========================================================================
    ws_info = wb.active
    ws_info.title = 'اطلاعات کلی'
    style_sheet_base(ws_info)

    ws_info.merge_cells('A1:D1')
    ws_info['A1'] = f'گزارش جامع ایجنت اختصاصی — {agent.title}'
    ws_info['A1'].fill = title_fill
    ws_info['A1'].font = title_font
    ws_info['A1'].alignment = align_center
    ws_info.row_dimensions[1].height = 34

    overview_rows = [
        ('عنوان ایجنت', agent.title, 'پلتفرم', agent.get_platform_display()),
        ('تاریخ تولید گزارش (تهران)', generated_at, 'لینک داشبورد وینجاب', f'{base}/agent/{agent.slug}/'),
        ('کل خاطرات ثبت‌شده', stats.get('total_memories', 0), 'در انتظار بررسی', stats.get('new_count', 0)),
        ('برگزیده برای سریال', stats.get('approved_count', 0), 'آرشیو شده', stats.get('rejected_count', 0)),
        ('کل کاربران شروع‌کننده', stats.get('total_users', 0), 'ثبت‌نام تکمیل‌شده', stats.get('registered_users', 0)),
        ('میانگین امتیاز AI (از ۱۰)', stats.get('avg_ai_score', 0), 'خاطرات ممتاز (امتیاز ۸+)', stats.get('high_score_count', 0)),
    ]

    r = 3
    for lbl1, val1, lbl2, val2 in overview_rows:
        ws_info.row_dimensions[r].height = 24
        for col, val, is_lbl in [(1, lbl1, True), (2, val1, False), (3, lbl2, True), (4, val2, False)]:
            cell = ws_info.cell(row=r, column=col, value=val)
            cell.border = border
            if is_lbl:
                cell.fill = subhead_fill
                cell.font = subhead_font
                cell.alignment = align_right
            else:
                cell.fill = white_fill
                cell.font = bold_font
                cell.alignment = align_center
                if isinstance(val, str) and val.startswith('http'):
                    cell.hyperlink = val
                    cell.font = link_font
                    cell.value = 'مشاهده داشبورد در وینجاب ↗'
        r += 1

    # تفکیک قالب‌های مدیا
    r += 1
    ws_info.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
    ws_info.cell(row=r, column=1, value='تفکیک بر اساس قالب خاطره')
    ws_info.merge_cells(start_row=r, start_column=3, end_row=r, end_column=4)
    ws_info.cell(row=r, column=3, value='تفکیک بر اساس دسته‌بندی موضوعی')
    style_header_row(ws_info, r, 4)

    media_rows = [
        ('متن', stats.get('text_count', 0)),
        ('صوت / ویس', stats.get('voice_count', 0)),
        ('تصویر', stats.get('photo_count', 0)),
        ('ویدیو', stats.get('video_count', 0)),
    ]
    cat_counter = Counter(m.get('ai_category') or 'سایر روایت‌ها' for m in memories)
    cat_rows = cat_counter.most_common(10)

    max_len = max(len(media_rows), len(cat_rows), 1)
    for idx in range(max_len):
        rr = r + 1 + idx
        ws_info.row_dimensions[rr].height = 22
        fill = zebra_fill if idx % 2 else white_fill
        if idx < len(media_rows):
            ws_info.cell(row=rr, column=1, value=media_rows[idx][0])
            ws_info.cell(row=rr, column=2, value=media_rows[idx][1])
        if idx < len(cat_rows):
            ws_info.cell(row=rr, column=3, value=cat_rows[idx][0])
            ws_info.cell(row=rr, column=4, value=cat_rows[idx][1])
        for c in range(1, 5):
            cell = ws_info.cell(row=rr, column=c)
            cell.fill = fill
            cell.font = body_font
            cell.border = border
            cell.alignment = align_center if c in (2, 4) else align_right

    # تفکیک بر اساس استان
    r_prov = r + max_len + 2
    ws_info.merge_cells(start_row=r_prov, start_column=1, end_row=r_prov, end_column=2)
    ws_info.cell(row=r_prov, column=1, value='تفکیک خاطرات بر اساس استان')
    style_header_row(ws_info, r_prov, 2)
    prov_counter = Counter((m.get('province') or 'ثبت نشده') for m in memories)
    for idx, (prov, cnt) in enumerate(prov_counter.most_common(35)):
        rr = r_prov + 1 + idx
        ws_info.row_dimensions[rr].height = 22
        fill = zebra_fill if idx % 2 else white_fill
        c1 = ws_info.cell(row=rr, column=1, value=prov)
        c2 = ws_info.cell(row=rr, column=2, value=cnt)
        for cell, al in [(c1, align_right), (c2, align_center)]:
            cell.fill = fill
            cell.font = body_font
            cell.border = border
            cell.alignment = al

    for col_idx, w in [(1, 28), (2, 24), (3, 28), (4, 28)]:
        ws_info.column_dimensions[get_column_letter(col_idx)].width = w

    # ==========================================================================
    # شیت ۲: خاطرات
    # ==========================================================================
    ws_mem = wb.create_sheet(title='خاطرات')
    style_sheet_base(ws_mem)

    mem_headers = [
        'کد پیگیری', 'نام فرستنده', 'شماره موبایل', 'استان', 'شهر',
        'قالب', 'حجم (MB)', 'دسته‌بندی موضوعی', 'امتیاز AI', 'وضعیت بررسی',
        'خلاصه هوش مصنوعی', 'متن کامل خاطره', 'تاریخ ثبت (شمسی)', 'لینک صفحه در وینجاب'
    ]
    for col_idx, title in enumerate(mem_headers, 1):
        ws_mem.cell(row=1, column=col_idx, value=title)
    style_header_row(ws_mem, 1, len(mem_headers))
    ws_mem.freeze_panes = 'A2'

    for idx, m in enumerate(memories, 2):
        ws_mem.row_dimensions[idx].height = 36
        fill = zebra_fill if idx % 2 else white_fill
        score = int(m.get('ai_score') or 0)
        detail_link = f"{base}/agent/{agent.slug}/memory/{m.get('tracking_code', '')}/"

        row_vals = [
            m.get('tracking_code', ''),
            m.get('full_name', '-'),
            m.get('phone', '-'),
            m.get('province', '') or '-',
            m.get('city', '') or '-',
            m.get('media_label', m.get('media_type', '')),
            m.get('size_mb', 0) or '-',
            m.get('ai_category', '-'),
            score if score > 0 else '-',
            m.get('status_label', m.get('review_status', '')),
            m.get('ai_summary', '') or '-',
            m.get('text_or_caption', '') or '-',
            m.get('created_jalali', '-'),
            'مشاهده جزئیات در وینجاب ↗',
        ]
        for c, val in enumerate(row_vals, 1):
            cell = ws_mem.cell(row=idx, column=c, value=val)
            cell.fill = fill
            cell.font = body_font
            cell.border = border
            cell.alignment = align_center if c in (1, 3, 6, 7, 9, 10, 13, 14) else align_right
            if c == 9 and score > 0:
                cell.font = bold_font
                cell.fill = score_high_fill if score >= 8 else (score_mid_fill if score >= 5 else score_low_fill)
            elif c == 14:
                cell.hyperlink = detail_link
                cell.font = link_font

    mem_widths = [18, 22, 16, 16, 16, 14, 11, 22, 11, 16, 36, 52, 20, 26]
    for col_idx, w in enumerate(mem_widths, 1):
        ws_mem.column_dimensions[get_column_letter(col_idx)].width = w

    # ==========================================================================
    # شیت ۳: کاربران
    # ==========================================================================
    ws_usr = wb.create_sheet(title='کاربران')
    style_sheet_base(ws_usr)

    usr_headers = [
        'نام و نام خانوادگی', 'شماره موبایل', 'وضعیت ثبت‌نام', 'تعداد کل خاطرات',
        'برگزیده سریال', 'آرشیو شده', 'میانگین امتیاز AI', 'تاریخ آخرین ارسال', 'لینک خاطرات کاربر در وینجاب'
    ]
    for col_idx, title in enumerate(usr_headers, 1):
        ws_usr.cell(row=1, column=col_idx, value=title)
    style_header_row(ws_usr, 1, len(usr_headers))
    ws_usr.freeze_panes = 'A2'

    for idx, u in enumerate(users, 2):
        ws_usr.row_dimensions[idx].height = 26
        fill = zebra_fill if idx % 2 else white_fill
        user_link = f"{base}/agent/{agent.slug}/?chat_id={u.get('chat_id', '')}"

        row_vals = [
            u.get('full_name', '-'),
            u.get('phone', '-'),
            u.get('step_label', '-'),
            int(u.get('memories_count') or 0),
            int(u.get('approved_count') or 0),
            int(u.get('rejected_count') or 0),
            u.get('avg_ai_score') or '-',
            u.get('last_memory_jalali', '-'),
            'مشاهده خاطرات در وینجاب ↗',
        ]
        for c, val in enumerate(row_vals, 1):
            cell = ws_usr.cell(row=idx, column=c, value=val)
            cell.fill = fill
            cell.font = body_font
            cell.border = border
            cell.alignment = align_center if c != 1 else align_right
            if c == 9:
                cell.hyperlink = user_link
                cell.font = link_font

    usr_widths = [24, 16, 18, 16, 14, 14, 16, 20, 28]
    for col_idx, w in enumerate(usr_widths, 1):
        ws_usr.column_dimensions[get_column_letter(col_idx)].width = w

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
