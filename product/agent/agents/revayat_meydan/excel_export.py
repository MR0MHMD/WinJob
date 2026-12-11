from collections import Counter
from io import BytesIO


def build_revayat_meydan_workbook(agent, stats: dict, stories: list, users: list, winners: list, generated_at: str, base_url: str) -> bytes:
    """
    ساخت فایل اکسل حرفه‌ای ۴ شیتی (کاملاً راست‌به‌چپ RTL با لینک‌های کلیک‌پذیر به صفحات وینجاب):
    - شیت ۱: اطلاعات کلی (شماره شب، آمار کل، قالب مدیا، استان و ۵ دسته‌بندی)
    - شیت ۲: روایت‌ها (همراه با متن پیاده‌سازی ویس، تاریخ اختیاری، امتیاز AI و لینک مستقیم جزئیات)
    - شیت ۳: کاربران (تعداد روایت / شانس قرعه‌کشی، وضعیت برنده‌شدن و لینک فیلتر روایت‌های کاربر)
    - شیت ۴: برندگان قرعه‌کشی (تاریخچه کامل برندگان تاییدشده و وضعیت ارسال پیام تبریک)
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()

    title_fill = PatternFill('solid', fgColor='0F172A')
    header_fill = PatternFill('solid', fgColor='0E7490')
    subhead_fill = PatternFill('solid', fgColor='1E293B')
    zebra_fill = PatternFill('solid', fgColor='F8FAFC')
    white_fill = PatternFill('solid', fgColor='FFFFFF')
    winner_fill = PatternFill('solid', fgColor='FEF9C3')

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
    ws_info['A1'] = f"گزارش جامع ایجنت «{agent.title}» — وین ایجنت"
    ws_info['A1'].fill = title_fill
    ws_info['A1'].font = title_font
    ws_info['A1'].alignment = align_center
    ws_info.row_dimensions[1].height = 36

    ws_info.merge_cells('A2:D2')
    ws_info['A2'] = f"شب {stats.get('night_number', 286)}ام میدان | زمان گزارش: {generated_at or '-'}"
    ws_info['A2'].fill = subhead_fill
    ws_info['A2'].font = subhead_font
    ws_info['A2'].alignment = align_center
    ws_info.row_dimensions[2].height = 24

    summary_rows = [
        ('کل روایت‌های ثبت‌شده', stats.get('total_stories', 0)),
        ('کل کاربران ربات', stats.get('total_users', 0)),
        ('کاربران با ثبت‌نام کامل', stats.get('completed_users', 0)),
        ('کاربران ثبت‌نام ناقص', stats.get('incomplete_users', 0)),
        ('روایت‌های واجد شرایط قرعه‌کشی', stats.get('eligible_stories_count', 0)),
        ('افراد واجد شرایط قرعه‌کشی', stats.get('eligible_users_count', 0)),
        ('تعداد برندگان ثبت‌شده تا الان', stats.get('winners_count', 0)),
        ('میانگین امتیاز هوشمند (از ۱۰)', stats.get('avg_score', 0)),
        ('روایت‌های ممتاز (امتیاز ۸ به بالا)', stats.get('high_score_count', 0)),
    ]

    ws_info.append(['شاخص کلیدی', 'مقدار', 'تفکیک دسته‌بندی‌ها', 'تعداد'])
    style_header_row(ws_info, 3, 4)

    cats = stats.get('categories', [])
    max_len = max(len(summary_rows), len(cats))
    for i in range(max_len):
        r = 4 + i
        ws_info.row_dimensions[r].height = 24
        k_label, k_val = summary_rows[i] if i < len(summary_rows) else ('', '')
        c_label, c_val = (cats[i]['name'], cats[i]['count']) if i < len(cats) else ('', '')
        vals = [k_label, k_val, c_label, c_val]
        fill = zebra_fill if i % 2 == 1 else white_fill
        for c_idx, val in enumerate(vals, start=1):
            cell = ws_info.cell(row=r, column=c_idx, value=val)
            cell.fill = fill
            cell.font = bold_font if c_idx in (2, 4) else body_font
            cell.alignment = align_center if c_idx in (2, 4) else align_right
            cell.border = border

    # Media breakdown
    m_start = 4 + max_len + 2
    ws_info.cell(row=m_start, column=1, value='قالب محتوا')
    ws_info.cell(row=m_start, column=2, value='تعداد')
    ws_info.cell(row=m_start, column=3, value='استان‌های پیشتاز')
    ws_info.cell(row=m_start, column=4, value='تعداد روایت')
    style_header_row(ws_info, m_start, 4)

    media_map = stats.get('media', {})
    media_rows = [
        ('متن', media_map.get('text', 0)),
        ('پیام / فایل صوتی', media_map.get('voice', 0)),
        ('تصویر', media_map.get('photo', 0)),
        ('ویدیو', media_map.get('video', 0)),
    ]
    top_provs = stats.get('top_provinces', [])
    m_max = max(len(media_rows), len(top_provs))
    for i in range(m_max):
        r = m_start + 1 + i
        ws_info.row_dimensions[r].height = 23
        ml, mv = media_rows[i] if i < len(media_rows) else ('', '')
        pl, pv = (top_provs[i]['name'], top_provs[i]['count']) if i < len(top_provs) else ('', '')
        fill = zebra_fill if i % 2 == 1 else white_fill
        for c_idx, val in enumerate([ml, mv, pl, pv], start=1):
            cell = ws_info.cell(row=r, column=c_idx, value=val)
            cell.fill = fill
            cell.font = bold_font if c_idx in (2, 4) else body_font
            cell.alignment = align_center if c_idx in (2, 4) else align_right
            cell.border = border

    for col_letter, width in [('A', 32), ('B', 16), ('C', 30), ('D', 16)]:
        ws_info.column_dimensions[col_letter].width = width

    # ==========================================================================
    # شیت ۲: روایت‌ها
    # ==========================================================================
    ws_st = wb.create_sheet(title='روایت‌ها')
    style_sheet_base(ws_st)

    st_headers = [
        'کد پیگیری', 'نام راوی', 'موبایل', 'استان', 'شهر', 'تاریخ اتفاق (اختیاری)',
        'قالب', 'دسته‌بندی', 'امتیاز AI', 'خلاصه هوشمند', 'متن / کپشن',
        'پیاده‌سازی ویس', 'تاریخ ثبت', 'لینک مشاهده در پنل',
    ]
    ws_st.append(st_headers)
    style_header_row(ws_st, 1, len(st_headers))
    ws_st.freeze_panes = 'A2'

    for idx, s in enumerate(stories, start=2):
        detail_url = f"{base}/agent/{agent.slug}/memory/{s['tracking_code']}/"
        row_vals = [
            s['tracking_code'], s['full_name'], s['phone'], s['province'], s['city'],
            s.get('event_date') or '-', s['media_label'], s['ai_category'], s['ai_score'],
            s['ai_summary'], s['text_or_caption'], s.get('transcript') or '',
            s['created_at_jalali'], 'مشاهده جزئیات',
        ]
        ws_st.append(row_vals)
        ws_st.row_dimensions[idx].height = 36
        fill = zebra_fill if idx % 2 == 1 else white_fill
        for c_idx in range(1, len(st_headers) + 1):
            cell = ws_st.cell(row=idx, column=c_idx)
            cell.fill = fill
            cell.font = body_font
            cell.border = border
            cell.alignment = align_center if c_idx in (1, 3, 6, 7, 9, 13, 14) else align_right
            if c_idx == 9:
                sc = int(s.get('ai_score') or 0)
                if sc >= 8:
                    cell.fill = score_high_fill
                elif sc >= 5:
                    cell.fill = score_mid_fill
                elif sc > 0:
                    cell.fill = score_low_fill
                cell.font = bold_font
            elif c_idx == 14:
                cell.hyperlink = detail_url
                cell.font = link_font

    st_widths = [15, 22, 16, 16, 16, 18, 14, 22, 11, 36, 40, 40, 20, 18]
    for i, w in enumerate(st_widths, start=1):
        ws_st.column_dimensions[get_column_letter(i)].width = w

    # ==========================================================================
    # شیت ۳: کاربران
    # ==========================================================================
    ws_u = wb.create_sheet(title='کاربران')
    style_sheet_base(ws_u)

    u_headers = [
        'نام و نام خانوادگی', 'موبایل', 'نام کاربری بله', 'وضعیت ثبت‌نام',
        'تعداد روایت (شانس قرعه‌کشی)', 'وضعیت قرعه‌کشی', 'تاریخ شروع', 'مشاهده روایت‌ها',
    ]
    ws_u.append(u_headers)
    style_header_row(ws_u, 1, len(u_headers))
    ws_u.freeze_panes = 'A2'

    for idx, u in enumerate(users, start=2):
        filter_url = f"{base}/agent/{agent.slug}/?chat_id={u['chat_id']}"
        row_vals = [
            u['full_name'], u['phone'], f"@{u['username']}" if u['username'] else '-',
            u['step_label'], u['stories_count'],
            '🏆 برنده شده' if u.get('is_winner') else 'واجد شرایط' if u['stories_count'] > 0 else 'بدون روایت',
            u['started_at_jalali'], 'مشاهده روایت‌ها',
        ]
        ws_u.append(row_vals)
        ws_u.row_dimensions[idx].height = 26
        fill = winner_fill if u.get('is_winner') else (zebra_fill if idx % 2 == 1 else white_fill)
        for c_idx in range(1, len(u_headers) + 1):
            cell = ws_u.cell(row=idx, column=c_idx)
            cell.fill = fill
            cell.font = bold_font if c_idx == 5 else body_font
            cell.border = border
            cell.alignment = align_center if c_idx in (2, 3, 4, 5, 6, 7, 8) else align_right
            if c_idx == 8:
                cell.hyperlink = filter_url
                cell.font = link_font

    u_widths = [24, 16, 18, 22, 22, 18, 20, 18]
    for i, w in enumerate(u_widths, start=1):
        ws_u.column_dimensions[get_column_letter(i)].width = w

    # ==========================================================================
    # شیت ۴: برندگان قرعه‌کشی
    # ==========================================================================
    ws_w = wb.create_sheet(title='برندگان قرعه‌کشی')
    style_sheet_base(ws_w)

    w_headers = [
        'شناسه برنده', 'نوبت قرعه‌کشی', 'نام و نام خانوادگی', 'شماره موبایل',
        'استان / شهر', 'کد روایت برنده', 'زمان قرعه‌کشی', 'وضعیت پیام تبریک', 'لینک روایت برنده',
    ]
    ws_w.append(w_headers)
    style_header_row(ws_w, 1, len(w_headers))
    ws_w.freeze_panes = 'A2'

    for idx, w in enumerate(winners, start=2):
        loc = f"{w['province']} - {w['city']}" if w.get('city') and w['city'] != w['province'] else (w.get('province') or '-')
        story_url = f"{base}/agent/{agent.slug}/memory/{w['tracking_code']}/" if w.get('tracking_code') else ''
        row_vals = [
            w['winner_id'], w['round_id'], w['full_name'], w['phone'], loc,
            w['tracking_code'], w['drawn_at_jalali'],
            '✅ ارسال شده' if w.get('notified') else '⏳ ارسال نشده',
            'مشاهده روایت' if story_url else '-',
        ]
        ws_w.append(row_vals)
        ws_w.row_dimensions[idx].height = 26
        fill = winner_fill if idx % 2 == 0 else white_fill
        for c_idx in range(1, len(w_headers) + 1):
            cell = ws_w.cell(row=idx, column=c_idx)
            cell.fill = fill
            cell.font = bold_font if c_idx in (3, 4) else body_font
            cell.border = border
            cell.alignment = align_center if c_idx != 3 else align_right
            if c_idx == 9 and story_url:
                cell.hyperlink = story_url
                cell.font = link_font

    w_widths = [18, 16, 24, 16, 22, 16, 20, 18, 16]
    for i, w in enumerate(w_widths, start=1):
        ws_w.column_dimensions[get_column_letter(i)].width = w

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
