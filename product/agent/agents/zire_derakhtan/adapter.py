from collections import defaultdict
from datetime import datetime, timedelta, timezone
import jdatetime


MEDIA_META = {
    'text': {'label': 'متن', 'icon': 'bi-file-text-fill', 'badge': 'is-text'},
    'voice': {'label': 'پیام صوتی', 'icon': 'bi-mic-fill', 'badge': 'is-voice'},
    'audio': {'label': 'فایل صوتی', 'icon': 'bi-music-note-beamed', 'badge': 'is-voice'},
    'photo': {'label': 'تصویر', 'icon': 'bi-image-fill', 'badge': 'is-photo'},
    'video': {'label': 'ویدیو', 'icon': 'bi-camera-video-fill', 'badge': 'is-video'},
}

STATUS_META = {
    'new': {'label': 'در انتظار بررسی', 'badge': 'is-new', 'icon': 'bi-hourglass-split'},
    'approved': {'label': 'برگزیده سریال', 'badge': 'is-approved', 'icon': 'bi-check-circle-fill'},
    'rejected': {'label': 'آرشیو شده', 'badge': 'is-rejected', 'icon': 'bi-archive-fill'},
}

STEP_LABELS = {
    'READY_FOR_MEMORY': ('ثبت‌نام کامل', 'is-approved'),
    'WAITING_LOCATION': ('در انتظار استان و شهر', 'is-new'),
    'WAITING_PHONE': ('در انتظار موبایل', 'is-new'),
    'WAITING_NAME': ('در انتظار نام', 'is-new'),
}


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
        tehran = dt.astimezone(timezone(timedelta(hours=3, minutes=30)))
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


def _build_chart_series(raw_memories: list) -> dict:
    tehran_tz = timezone(timedelta(hours=3, minutes=30))
    now_tehran = datetime.now(tehran_tz).date()

    counts_by_day = defaultdict(lambda: {'total': 0, 'approved': 0, 'high': 0})
    for m in raw_memories:
        dt = _parse_dt(m.get('created_at', ''))
        if not dt:
            continue
        day = dt.astimezone(tehran_tz).date()
        counts_by_day[day]['total'] += 1
        if m.get('review_status') == 'approved':
            counts_by_day[day]['approved'] += 1
        if int(m.get('ai_score') or 0) >= 8:
            counts_by_day[day]['high'] += 1

    series = {}
    for key, days in [('7d', 7), ('14d', 14), ('30d', 30)]:
        labels, totals, approveds = [], [], []
        for offset in range(days - 1, -1, -1):
            d = now_tehran - timedelta(days=offset)
            jd = jdatetime.date.fromgregorian(date=d)
            labels.append(jd.strftime('%m/%d'))
            totals.append(counts_by_day[d]['total'])
            approveds.append(counts_by_day[d]['approved'])
        series[key] = {'labels': labels, 'total': totals, 'approved': approveds}
    return series


def adapt_dashboard_payload(raw_data: dict) -> dict:
    stats = raw_data.get('stats') or {}
    raw_memories = raw_data.get('memories') or []
    raw_users = raw_data.get('users') or []

    memories = []
    seen_codes = set()
    categories_set = set()
    provinces_set = set()
    for item in raw_memories:
        code = str(item.get('tracking_code') or '')
        if not code or code in seen_codes:
            continue
        seen_codes.add(code)
        if item.get('ai_category'):
            categories_set.add(str(item.get('ai_category')).strip())
        if item.get('province'):
            provinces_set.add(str(item.get('province')).strip())
        m_type = item.get('media_type', 'text')
        r_status = item.get('review_status', 'new')
        score = int(item.get('ai_score') or 0)
        size_bytes = int(item.get('file_size_bytes') or 0)

        m_info = MEDIA_META.get(m_type, MEDIA_META['text'])
        s_info = STATUS_META.get(r_status, STATUS_META['new'])

        memories.append({
            **item,
            'media_label': m_info['label'],
            'media_icon': m_info['icon'],
            'media_badge': m_info['badge'],
            'status_label': s_info['label'],
            'status_badge': s_info['badge'],
            'status_icon': s_info['icon'],
            'score_tier': _score_tier(score),
            'size_mb': round(size_bytes / (1024 * 1024), 2) if size_bytes > 0 else 0,
            'province': str(item.get('province') or '').strip(),
            'city': str(item.get('city') or '').strip(),
            'created_jalali': _to_jalali(item.get('created_at', '')),
        })

    # If n8n v1 didn't send 'users' yet, derive fallback list from memories
    users = []
    if raw_users:
        for u in raw_users:
            step_lbl, step_cls = STEP_LABELS.get(u.get('step', ''), ('نامشخص', 'is-new'))
            users.append({
                **u,
                'step_label': step_lbl,
                'step_badge': step_cls,
                'created_jalali': _to_jalali(u.get('created_at', '')),
                'last_memory_jalali': _to_jalali(u.get('last_memory_at', '')) if u.get('last_memory_at') else '—',
            })
    else:
        grouped = {}
        for m in memories:
            cid = str(m.get('chat_id') or '')
            if not cid:
                continue
            if cid not in grouped:
                grouped[cid] = {
                    'chat_id': cid,
                    'full_name': m.get('full_name') or '-',
                    'phone': m.get('phone') or '-',
                    'national_id': m.get('national_id') or '-',
                    'step': 'READY_FOR_MEMORY',
                    'step_label': 'ثبت‌نام کامل',
                    'step_badge': 'is-approved',
                    'is_registered': True,
                    'memories_count': 0,
                    'approved_count': 0,
                    'rejected_count': 0,
                    'avg_ai_score': 0,
                    '_score_sum': 0,
                    '_score_cnt': 0,
                    'created_jalali': m.get('created_jalali', '-'),
                    'last_memory_jalali': m.get('created_jalali', '-'),
                }
            g = grouped[cid]
            g['memories_count'] += 1
            if m.get('review_status') == 'approved':
                g['approved_count'] += 1
            if m.get('review_status') == 'rejected':
                g['rejected_count'] += 1
            sc = int(m.get('ai_score') or 0)
            if sc > 0:
                g['_score_sum'] += sc
                g['_score_cnt'] += 1
        for g in grouped.values():
            g['avg_ai_score'] = round(g['_score_sum'] / g['_score_cnt'], 1) if g['_score_cnt'] else 0
            users.append(g)
        users.sort(key=lambda x: x['memories_count'], reverse=True)

    by_media = stats.get('by_media') or {}
    by_status = stats.get('by_status') or {}

    return {
        'generated_at': _to_jalali(raw_data.get('generated_at', '')),
        'stats': {
            'total_users': int(stats.get('total_users') or len(users)),
            'registered_users': int(stats.get('registered_users') or len(users)),
            'total_memories': int(stats.get('total_memories') or len(memories)),
            'filtered_count': int(stats.get('filtered_count') or len(memories)),
            'avg_ai_score': stats.get('avg_ai_score') or 0,
            'high_score_count': int(stats.get('high_score_count') or 0),
            'text_count': int(by_media.get('text') or 0),
            'voice_count': int(by_media.get('voice') or 0) + int(by_media.get('audio') or 0),
            'photo_count': int(by_media.get('photo') or 0),
            'video_count': int(by_media.get('video') or 0),
            'new_count': int(by_status.get('new') or 0),
            'approved_count': int(by_status.get('approved') or 0),
            'rejected_count': int(by_status.get('rejected') or 0),
        },
        'chart_series': _build_chart_series(raw_memories),
        'facets': {
            'categories': sorted(categories_set),
            'provinces': sorted(provinces_set),
        },
        'users': users,
        'memories': memories,
    }
