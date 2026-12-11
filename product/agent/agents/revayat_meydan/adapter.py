from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import jdatetime


TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))

MEDIA_META = {
    'text': {'label': 'متن', 'icon': 'bi-file-text-fill', 'badge': 'is-text'},
    'voice': {'label': 'پیام صوتی', 'icon': 'bi-mic-fill', 'badge': 'is-voice'},
    'audio': {'label': 'فایل صوتی', 'icon': 'bi-music-note-beamed', 'badge': 'is-voice'},
    'photo': {'label': 'تصویر', 'icon': 'bi-image-fill', 'badge': 'is-photo'},
    'video': {'label': 'ویدیو', 'icon': 'bi-camera-video-fill', 'badge': 'is-video'},
}

STEP_LABELS = {
    'READY': ('ثبت‌نام کامل', 'is-approved'),
    'WAITING_LOCATION': ('در انتظار استان و شهر', 'is-new'),
    'WAITING_PHONE': ('در انتظار موبایل', 'is-new'),
    'WAITING_NAME': ('در انتظار نام', 'is-new'),
    'EDIT_NAME': ('در حال ویرایش نام', 'is-new'),
    'EDIT_PHONE': ('در حال ویرایش موبایل', 'is-new'),
    'NEW': ('شروع اولیه', 'is-new'),
}

REVAYAT_CATEGORIES = [
    'خاطره و اتفاق خاص',
    'حس‌وحال و دل‌نوشته',
    'گزارش میدانی',
    'پیشنهاد و نقد سازنده',
    'مستند تصویری / صوتی',
]

LOTTERY_RANGE_LABELS = {
    'today': 'امروز',
    '3d': '۳ روز گذشته',
    '7d': '۷ روز گذشته',
    '30d': 'ماه گذشته',
    'all': 'کل بازه (همه روایت‌ها)',
}


def mask_phone(phone: str) -> str:
    s = str(phone or '').strip()
    if len(s) >= 8:
        return f"{s[:4]}***{s[-4:]}"
    return s or '-'


def _parse_dt(iso_str: str):
    if not iso_str:
        return None
    try:
        cleaned = str(iso_str).replace('Z', '+00:00')
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _to_jalali(iso_str: str) -> str:
    dt = _parse_dt(iso_str)
    if not dt:
        return str(iso_str)[:16] if iso_str else '-'
    try:
        tehran = dt.astimezone(TEHRAN_TZ)
        jdt = jdatetime.datetime.fromgregorian(datetime=tehran)
        return jdt.strftime('%Y/%m/%d • %H:%M')
    except Exception:
        return str(iso_str)[:16]


def _score_tier(score: int) -> str:
    if score >= 8:
        return 'is-high'
    if score >= 5:
        return 'is-mid'
    if score > 0:
        return 'is-low'
    return 'is-none'


def _calc_night_number(raw_val=None) -> int:
    if raw_val:
        try:
            return max(1, int(raw_val))
        except (TypeError, ValueError):
            pass
    tehran_now = datetime.now(TEHRAN_TZ).date()
    start_day = date(2026, 3, 1)  # ۱۰ اسفند ۱۴۰۴
    return max(1, (tehran_now - start_day).days + 1)


def filter_stories_by_date_range(stories: list, date_range: str) -> list:
    """فیلتر کردن روایت‌ها بر اساس بازه زمانی انتخابی در وقت رسمی تهران."""
    key = (date_range or 'all').strip().lower()
    if key not in ('today', '3d', '7d', '30d'):
        return list(stories)

    now_tehran = datetime.now(TEHRAN_TZ)
    if key == 'today':
        cutoff = now_tehran.replace(hour=0, minute=0, second=0, microsecond=0)
    elif key == '3d':
        cutoff = now_tehran - timedelta(days=3)
    elif key == '7d':
        cutoff = now_tehran - timedelta(days=7)
    else:  # 30d
        cutoff = now_tehran - timedelta(days=30)

    out = []
    for s in stories:
        dt = _parse_dt(s.get('created_at', ''))
        if not dt:
            continue
        if dt.astimezone(TEHRAN_TZ) >= cutoff:
            out.append(s)
    return out


def compute_lottery_pools(stories: list, winner_chat_ids: set) -> dict:
    """محاسبه آمار سبد قرعه‌کشی برای هر بازه زمانی جهت نمایش زنده در مودال."""
    pools = {}
    for key in ('today', '3d', '7d', '30d', 'all'):
        ranged = filter_stories_by_date_range(stories, key)
        eligible = [s for s in ranged if s.get('chat_id') and s['chat_id'] not in winner_chat_ids]
        unique_users = {s['chat_id'] for s in eligible}
        pools[key] = {
            'label': LOTTERY_RANGE_LABELS[key],
            'stories_count': len(eligible),
            'users_count': len(unique_users),
        }
    return pools


def _build_chart_series(raw_stories: list) -> dict:
    now_dt_tehran = datetime.now(TEHRAN_TZ)
    now_date_tehran = now_dt_tehran.date()
    current_hour_start = now_dt_tehran.replace(minute=0, second=0, microsecond=0)

    counts_by_day = defaultdict(lambda: {'total': 0, 'high': 0})
    counts_by_hour = defaultdict(lambda: {'total': 0, 'high': 0})

    for m in raw_stories:
        dt = _parse_dt(m.get('created_at', ''))
        if not dt:
            continue
        t_dt = dt.astimezone(TEHRAN_TZ)
        is_high = int(m.get('ai_score') or 0) >= 8

        day = t_dt.date()
        counts_by_day[day]['total'] += 1
        if is_high:
            counts_by_day[day]['high'] += 1

        hour_bucket = (t_dt.date(), t_dt.hour)
        counts_by_hour[hour_bucket]['total'] += 1
        if is_high:
            counts_by_hour[hour_bucket]['high'] += 1

    series = {}

    # ۲۴ ساعت گذشته (ساعتی)
    h_labels, h_totals, h_highs = [], [], []
    for offset in range(23, -1, -1):
        slot = current_hour_start - timedelta(hours=offset)
        bkey = (slot.date(), slot.hour)
        h_labels.append(slot.strftime('%H:00'))
        h_totals.append(counts_by_hour[bkey]['total'])
        h_highs.append(counts_by_hour[bkey]['high'])
    series['24h'] = {'labels': h_labels, 'total': h_totals, 'high': h_highs}

    # ۷، ۱۴ و ۳۰ روز گذشته (روزانه)
    for key, days in [('7d', 7), ('14d', 14), ('30d', 30)]:
        labels, totals, highs = [], [], []
        for offset in range(days - 1, -1, -1):
            d = now_date_tehran - timedelta(days=offset)
            jd = jdatetime.date.fromgregorian(date=d)
            labels.append(jd.strftime('%m/%d'))
            totals.append(counts_by_day[d]['total'])
            highs.append(counts_by_day[d]['high'])
        series[key] = {'labels': labels, 'total': totals, 'high': highs}
    return series


def adapt_dashboard_payload(raw: dict) -> dict:
    raw_stories = raw.get('memories') or raw.get('stories') or []
    raw_users = raw.get('users') or []
    raw_winners = raw.get('winners') or []

    # Deduplicate stories by tracking_code
    seen_codes = set()
    stories = []
    stories_by_chat = Counter()
    provinces_by_chat = defaultdict(list)
    scores_by_chat = defaultdict(list)

    for m in raw_stories:
        code = str(m.get('tracking_code') or '').strip()
        if not code or code in seen_codes:
            continue
        seen_codes.add(code)

        mtype = str(m.get('media_type') or 'text').lower()
        mmeta = MEDIA_META.get(mtype, MEDIA_META['text'])
        try:
            score = int(m.get('ai_score') or 0)
        except (TypeError, ValueError):
            score = 0

        chat_id = str(m.get('chat_id') or '')
        province = str(m.get('province') or 'ثبت نشده').strip() or 'ثبت نشده'
        if chat_id:
            stories_by_chat[chat_id] += 1
            if province != 'ثبت نشده' and province not in provinces_by_chat[chat_id]:
                provinces_by_chat[chat_id].append(province)
            if score > 0:
                scores_by_chat[chat_id].append(score)

        stories.append({
            'tracking_code': code,
            'chat_id': chat_id,
            'username': str(m.get('username') or ''),
            'full_name': str(m.get('full_name') or 'کاربر بدون نام'),
            'phone': str(m.get('phone') or ''),
            'masked_phone': mask_phone(m.get('phone') or ''),
            'province': province,
            'city': str(m.get('city') or ''),
            'event_date': str(m.get('event_date') or ''),
            'media_type': mtype,
            'media_label': mmeta['label'],
            'media_icon': mmeta['icon'],
            'media_badge': mmeta['badge'],
            'file_id': str(m.get('file_id') or ''),
            'text_or_caption': str(m.get('text_or_caption') or ''),
            'transcript': str(m.get('transcript') or ''),
            'ai_score': score,
            'score_tier': _score_tier(score),
            'ai_category': str(m.get('ai_category') or 'خاطره و اتفاق خاص'),
            'ai_summary': str(m.get('ai_summary') or ''),
            'created_at': str(m.get('created_at') or ''),
            'created_at_jalali': _to_jalali(m.get('created_at') or ''),
        })

    stories.sort(key=lambda x: x.get('created_at', ''), reverse=True)

    # Deduplicate winners
    seen_win = set()
    winners = []
    winner_chat_ids = set()
    winner_by_chat = {}
    for w in raw_winners:
        wid = str(w.get('winner_id') or '').strip()
        if not wid or wid in seen_win:
            continue
        seen_win.add(wid)
        cid = str(w.get('chat_id') or '')
        if cid:
            winner_chat_ids.add(cid)
        notified_raw = w.get('notified')
        notified = notified_raw is True or str(notified_raw).lower() == 'true'
        item = {
            'winner_id': wid,
            'round_id': str(w.get('round_id') or ''),
            'tracking_code': str(w.get('tracking_code') or ''),
            'chat_id': cid,
            'full_name': str(w.get('full_name') or 'کاربر'),
            'phone': str(w.get('phone') or ''),
            'masked_phone': mask_phone(w.get('phone') or ''),
            'province': str(w.get('province') or ''),
            'city': str(w.get('city') or ''),
            'media_type': str(w.get('media_type') or 'text'),
            'drawn_at': str(w.get('drawn_at') or ''),
            'drawn_at_jalali': _to_jalali(w.get('drawn_at') or ''),
            'notified': notified,
            'notified_at_jalali': _to_jalali(w.get('notified_at') or '') if w.get('notified_at') else '',
        }
        winners.append(item)
    winners.sort(key=lambda x: x.get('drawn_at', ''), reverse=True)
    for w in winners:
        if w['chat_id'] and w['chat_id'] not in winner_by_chat:
            winner_by_chat[w['chat_id']] = w

    # Deduplicate users
    seen_users = set()
    users = []
    completed_users = 0
    for u in raw_users:
        cid = str(u.get('chat_id') or '').strip()
        if not cid or cid in seen_users:
            continue
        seen_users.add(cid)
        state = str(u.get('state') or 'NEW')
        raw_name = str(u.get('full_name') or '').strip()
        raw_phone = str(u.get('phone') or '').strip()
        is_registered = bool(raw_name and raw_phone and raw_phone != '-') or state == 'READY'
        if is_registered:
            completed_users += 1

        step_label, step_badge = STEP_LABELS.get(state, (state, 'is-new'))
        actual_count = stories_by_chat.get(cid, int(u.get('stories_count') or 0))
        u_scores = scores_by_chat.get(cid, [])
        u_avg_score = round(sum(u_scores) / len(u_scores), 1) if u_scores else 0.0
        u_provinces = provinces_by_chat.get(cid, [])
        w_info = winner_by_chat.get(cid)

        users.append({
            'chat_id': cid,
            'username': str(u.get('username') or ''),
            'full_name': raw_name or 'ثبت نشده',
            'phone': raw_phone or '-',
            'masked_phone': mask_phone(raw_phone),
            'state': state,
            'is_registered': is_registered,
            'step_label': step_label,
            'step_badge': step_badge,
            'stories_count': actual_count,
            'avg_score': u_avg_score,
            'provinces': u_provinces,
            'primary_province': u_provinces[0] if u_provinces else ((w_info or {}).get('province') or '-'),
            'is_winner': cid in winner_chat_ids,
            'winner_id': (w_info or {}).get('winner_id', ''),
            'winner_tracking_code': (w_info or {}).get('tracking_code', ''),
            'winner_drawn_at': (w_info or {}).get('drawn_at', ''),
            'winner_drawn_at_jalali': (w_info or {}).get('drawn_at_jalali', ''),
            'winner_notified': bool((w_info or {}).get('notified', False)),
            'started_at': str(u.get('started_at') or ''),
            'started_at_jalali': _to_jalali(u.get('started_at') or ''),
            'updated_at_jalali': _to_jalali(u.get('updated_at') or ''),
        })
    users.sort(key=lambda x: (x['stories_count'], x['full_name']), reverse=True)

    # Stats & Analytics
    media_counts = Counter(s['media_type'] for s in stories)
    cat_counts = Counter(s['ai_category'] for s in stories)
    prov_counts = Counter(s['province'] for s in stories if s['province'] and s['province'] != 'ثبت نشده')

    scored = [s['ai_score'] for s in stories if s['ai_score'] > 0]
    avg_score = round(sum(scored) / len(scored), 1) if scored else 0.0
    high_score_count = sum(1 for sc in scored if sc >= 8)

    lottery_pools = compute_lottery_pools(stories, winner_chat_ids)
    eligible_all = lottery_pools['all']

    stats = {
        'total_stories': len(stories),
        'total_users': len(users),
        'completed_users': completed_users,
        'incomplete_users': max(0, len(users) - completed_users),
        'avg_score': avg_score,
        'high_score_count': high_score_count,
        'winners_count': len(winners),
        'eligible_stories_count': eligible_all['stories_count'],
        'eligible_users_count': eligible_all['users_count'],
        'night_number': _calc_night_number(raw.get('night_number')),
        'media': {
            'text': media_counts.get('text', 0),
            'voice': media_counts.get('voice', 0) + media_counts.get('audio', 0),
            'photo': media_counts.get('photo', 0),
            'video': media_counts.get('video', 0),
        },
        'categories': [
            {'name': name, 'count': cat_counts.get(name, 0)}
            for name in REVAYAT_CATEGORIES
        ],
        'top_provinces': [
            {'name': p, 'count': c} for p, c in prov_counts.most_common(8)
        ],
    }

    return {
        'stats': stats,
        'stories': stories,
        'users': users,
        'winners': winners,
        'lottery_pools': lottery_pools,
        'chart_series': _build_chart_series(stories),
        'generated_at': _to_jalali(raw.get('generated_at') or ''),
    }
