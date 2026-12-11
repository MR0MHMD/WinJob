import json
import math
import secrets
from datetime import datetime, timezone
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from product.agent.client import N8nAgentClient, N8nClientError
from product.agent.permissions import get_accessible_agents, is_agent_super_admin
from .adapter import (
    LOTTERY_RANGE_LABELS,
    REVAYAT_CATEGORIES,
    adapt_dashboard_payload,
    filter_stories_by_date_range,
    mask_phone,
)


IRAN_PROVINCES = [
    'آذربایجان شرقی', 'آذربایجان غربی', 'اردبیل', 'اصفهان', 'البرز', 'ایلام',
    'بوشهر', 'تهران', 'چهارمحال و بختیاری', 'خراسان جنوبی', 'خراسان رضوی', 'خراسان شمالی',
    'خوزستان', 'زنجان', 'سمنان', 'سیستان و بلوچستان', 'فارس', 'قزوین', 'قم',
    'کردستان', 'کرمان', 'کرمانشاه', 'کهگیلویه و بویراحمد', 'گلستان', 'گیلان',
    'لرستان', 'مازندران', 'مرکزی', 'هرمزگان', 'همدان', 'یزد',
]

STORIES_PER_PAGE = 25
USERS_PER_PAGE = 50


def _paginate_list(items: list, raw_page, per_page: int) -> tuple[list, dict]:
    """صفحه‌بندی استاندارد با پنجره هوشمند شماره صفحات برای رندر اولیه و AJAX."""
    total_items = len(items)
    total_pages = max(1, math.ceil(total_items / per_page)) if total_items else 1
    try:
        page = int(raw_page or 1)
    except (TypeError, ValueError):
        page = 1
    page = max(1, min(page, total_pages))

    start = (page - 1) * per_page
    end = start + per_page
    sliced = items[start:end]

    # ساخت لیست هوشمند شماره صفحات (با سه‌نقطه برای تعداد صفحات زیاد)
    if total_pages <= 7:
        page_numbers = list(range(1, total_pages + 1))
    else:
        window = sorted({1, total_pages, page, max(1, page - 1), min(total_pages, page + 1)})
        page_numbers = []
        prev = None
        for p in window:
            if prev is not None and p - prev > 1:
                page_numbers.append('...')
            page_numbers.append(p)
            prev = p

    pagination = {
        'page': page,
        'per_page': per_page,
        'total_items': total_items,
        'total_pages': total_pages,
        'has_prev': page > 1,
        'has_next': page < total_pages,
        'prev_page': page - 1 if page > 1 else 1,
        'next_page': page + 1 if page < total_pages else total_pages,
        'start_index': start + 1 if total_items else 0,
        'end_index': min(end, total_items),
        'page_numbers': page_numbers,
    }
    return sliced, pagination


def _lottery_webhook_url(agent) -> str:
    if agent.n8n_review_url:
        return agent.n8n_review_url
    dash = (agent.n8n_dashboard_url or '').rstrip('/')
    if dash.endswith('/dashboard'):
        return dash[:-len('/dashboard')] + '/lottery'
    return ''


def _detect_media_format(raw_bytes: bytes, upstream_ct: str, media_type_hint: str) -> tuple[str, str]:
    head = raw_bytes[:16]
    if head.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg', '.jpg'
    if head.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png', '.png'
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'image/webp', '.webp'
    if head.startswith(b'GIF8'):
        return 'image/gif', '.gif'
    if head.startswith(b'OggS'):
        return 'audio/ogg', '.ogg'
    if head.startswith(b'ID3') or head[:2] in (b'\xff\xfb', b'\xff\xf3', b'\xff\xf2'):
        return 'audio/mpeg', '.mp3'
    if head[:4] == b'RIFF' and head[8:12] == b'WAVE':
        return 'audio/wav', '.wav'
    if len(head) >= 12 and head[4:8] == b'ftyp':
        if media_type_hint in ('voice', 'audio'):
            return 'audio/mp4', '.m4a'
        return 'video/mp4', '.mp4'
    if head.startswith(b'\x1a\x45\xdf\xa3'):
        return 'video/webm', '.webm'

    ct = (upstream_ct or '').split(';')[0].strip().lower()
    ct_map = {
        'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp',
        'audio/ogg': '.ogg', 'audio/mpeg': '.mp3', 'audio/mp4': '.m4a',
        'audio/wav': '.wav', 'video/mp4': '.mp4', 'video/webm': '.webm',
    }
    if ct in ct_map:
        return ct, ct_map[ct]

    hint_map = {
        'photo': ('image/jpeg', '.jpg'),
        'video': ('video/mp4', '.mp4'),
        'voice': ('audio/ogg', '.ogg'),
        'audio': ('audio/mpeg', '.mp3'),
    }
    return hint_map.get(media_type_hint, ('application/octet-stream', '.bin'))


def _apply_local_filters(stories: list, filters: dict) -> list:
    mtype = filters.get('media_type', 'all')
    category = filters.get('category', 'all')
    province = filters.get('province', 'all')
    chat_id = filters.get('chat_id', '')
    q = (filters.get('q') or '').lower()
    try:
        min_score = int(filters.get('min_score') or 0)
    except ValueError:
        min_score = 0

    out = []
    for m in stories:
        if mtype and mtype != 'all':
            if mtype == 'voice' and m.get('media_type') not in ('voice', 'audio'):
                continue
            elif mtype != 'voice' and m.get('media_type') != mtype:
                continue
        if category and category != 'all' and str(m.get('ai_category') or '').strip() != category:
            continue
        if province and province != 'all' and str(m.get('province') or '').strip() != province:
            continue
        if chat_id and str(m.get('chat_id')) != str(chat_id):
            continue
        if min_score > 0 and int(m.get('ai_score') or 0) < min_score:
            continue
        if q:
            hay = (
                f"{m.get('tracking_code','')} {m.get('full_name','')} {m.get('phone','')} "
                f"{m.get('province','')} {m.get('city','')} {m.get('event_date','')} "
                f"{m.get('text_or_caption','')} {m.get('transcript','')} "
                f"{m.get('ai_category','')} {m.get('ai_summary','')}"
            ).lower()
            if q not in hay:
                continue
        out.append(m)

    sort_by = filters.get('sort', 'newest')
    if sort_by == 'score_desc':
        out.sort(key=lambda x: (int(x.get('ai_score') or 0), str(x.get('created_at') or '')), reverse=True)
    return out


def _apply_user_filters(users: list, filters: dict) -> list:
    """فیلتر و مرتب‌سازی زنده همه کاربران (ثبت‌نام کامل، ثبت‌نام ناقص و برندگان)."""
    q = (filters.get('q') or '').strip().lower()
    status = (filters.get('status') or 'all').strip().lower()
    province = (filters.get('province') or 'all').strip()
    sort_by = (filters.get('sort') or 'stories_desc').strip().lower()

    out = []
    for u in users:
        is_reg = bool(u.get('is_registered'))
        if status == 'completed' and not is_reg:
            continue
        elif status == 'incomplete' and is_reg:
            continue
        elif status == 'winners' and not u.get('is_winner'):
            continue
        elif status == 'has_story' and int(u.get('stories_count') or 0) <= 0:
            continue
        elif status == 'no_story' and int(u.get('stories_count') or 0) > 0:
            continue

        if province and province != 'all':
            u_provs = u.get('provinces') or []
            if province not in u_provs and u.get('primary_province') != province:
                continue

        if q:
            hay = (
                f"{u.get('full_name', '')} {u.get('phone', '')} {u.get('username', '')} "
                f"{u.get('primary_province', '')} {u.get('winner_tracking_code', '')} "
                f"{u.get('step_label', '')} {u.get('chat_id', '')}"
            ).lower()
            if q not in hay:
                continue

        out.append(u)

    if sort_by == 'winner_newest':
        out.sort(key=lambda x: (str(x.get('winner_drawn_at') or ''), int(x.get('stories_count') or 0)), reverse=True)
    elif sort_by == 'newest':
        out.sort(key=lambda x: str(x.get('started_at') or ''), reverse=True)
    elif sort_by == 'oldest':
        out.sort(key=lambda x: str(x.get('started_at') or ''))
    elif sort_by == 'score_desc':
        out.sort(key=lambda x: (float(x.get('avg_score') or 0), int(x.get('stories_count') or 0)), reverse=True)
    elif sort_by == 'name_asc':
        out.sort(key=lambda x: str(x.get('full_name') or ''))
    else:  # stories_desc
        out.sort(key=lambda x: (int(x.get('stories_count') or 0), 1 if x.get('is_registered') else 0, float(x.get('avg_score') or 0), str(x.get('started_at') or '')), reverse=True)

    return out


def _empty_adapted():
    return {
        'stats': {
            'total_stories': 0, 'total_users': 0, 'completed_users': 0, 'incomplete_users': 0,
            'avg_score': 0.0, 'high_score_count': 0, 'winners_count': 0,
            'eligible_stories_count': 0, 'eligible_users_count': 0, 'night_number': 286,
            'media': {'text': 0, 'voice': 0, 'photo': 0, 'video': 0},
            'categories': [{'name': c, 'count': 0} for c in REVAYAT_CATEGORIES],
            'top_provinces': [],
        },
        'stories': [],
        'users': [],
        'winners': [],
        'lottery_pools': {
            k: {'label': v, 'stories_count': 0, 'users_count': 0}
            for k, v in LOTTERY_RANGE_LABELS.items()
        },
        'chart_series': {
            '24h': {'labels': [], 'total': [], 'high': []},
            '7d': {'labels': [], 'total': [], 'high': []},
            '14d': {'labels': [], 'total': [], 'high': []},
            '30d': {'labels': [], 'total': [], 'high': []},
        },
        'generated_at': '',
    }


def _common_context(request, agent, can_manage: bool, active_subpage: str):
    return {
        'agent': agent,
        'can_manage': can_manage,
        'accessible_agents': list(get_accessible_agents(request.user)),
        'is_agent_super_admin': is_agent_super_admin(request.user),
        'active_subpage': active_subpage,
        'noindex': True,
    }


@require_GET
def dashboard_view(request, agent, can_manage: bool):
    client = N8nAgentClient(agent)
    force_refresh = request.GET.get('refresh') == '1'
    filters = {
        'media_type': request.GET.get('media_type', 'all'),
        'category': request.GET.get('category', 'all'),
        'province': request.GET.get('province', 'all'),
        'min_score': request.GET.get('min_score', '0'),
        'sort': request.GET.get('sort', 'newest'),
        'chat_id': request.GET.get('chat_id', ''),
        'q': request.GET.get('q', '').strip(),
    }

    error_message = ''
    try:
        raw = client.fetch_dashboard(force_refresh=force_refresh)
        adapted = adapt_dashboard_payload(raw)
    except N8nClientError as exc:
        error_message = str(exc)
        adapted = _empty_adapted()

    filtered_stories = _apply_local_filters(adapted['stories'], filters)
    paged_stories, pagination = _paginate_list(filtered_stories, request.GET.get('page', 1), STORIES_PER_PAGE)

    all_provinces = sorted(
        set(IRAN_PROVINCES) | {m['province'] for m in adapted['stories'] if m.get('province') and m['province'] != 'ثبت نشده'}
    )
    all_categories = list(dict.fromkeys(
        REVAYAT_CATEGORIES + [m['ai_category'] for m in adapted['stories'] if m.get('ai_category')]
    ))

    context = {
        **_common_context(request, agent, can_manage, 'dashboard'),
        'stats': adapted['stats'],
        'stories': paged_stories,
        'winners': adapted['winners'],
        'recent_winners': adapted['winners'][:5],
        'total_filtered': len(filtered_stories),
        'pagination': pagination,
        'pagination_json': json.dumps(pagination, ensure_ascii=False),
        'chart_series_json': json.dumps(adapted['chart_series'], ensure_ascii=False),
        'stats_json': json.dumps(adapted['stats'], ensure_ascii=False),
        'lottery_pools_json': json.dumps(adapted['lottery_pools'], ensure_ascii=False),
        'generated_at': adapted['generated_at'],
        'filters': filters,
        'provinces': all_provinces,
        'categories': all_categories,
        'error_message': error_message,
        'delete_url': reverse('agent:delete', kwargs={'slug': agent.slug}),
        'media_url': reverse('agent:media', kwargs={'slug': agent.slug}),
        'memories_api_url': reverse('agent:memories_api', kwargs={'slug': agent.slug}),
        'export_excel_url': reverse('agent:export_excel', kwargs={'slug': agent.slug}),
        'lottery_draw_url': reverse('agent:lottery_draw', kwargs={'slug': agent.slug}),
        'lottery_save_url': reverse('agent:lottery_save', kwargs={'slug': agent.slug}),
        'lottery_notify_url': reverse('agent:lottery_notify', kwargs={'slug': agent.slug}),
        'lottery_delete_winner_url': reverse('agent:lottery_delete_winner', kwargs={'slug': agent.slug}),
    }
    return render(request, 'product/agent/agents/revayat_meydan/dashboard.html', context)


@require_GET
def memories_api_view(request, agent, can_manage: bool):
    client = N8nAgentClient(agent)
    filters = {
        'media_type': request.GET.get('media_type', 'all'),
        'category': request.GET.get('category', 'all'),
        'province': request.GET.get('province', 'all'),
        'min_score': request.GET.get('min_score', '0'),
        'sort': request.GET.get('sort', 'newest'),
        'chat_id': request.GET.get('chat_id', ''),
        'q': request.GET.get('q', '').strip(),
    }
    try:
        raw = client.fetch_dashboard(force_refresh=(request.GET.get('refresh') == '1'))
        adapted = adapt_dashboard_payload(raw)
    except N8nClientError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=502)

    filtered = _apply_local_filters(adapted['stories'], filters)
    paged, pagination = _paginate_list(filtered, request.GET.get('page', 1), STORIES_PER_PAGE)

    media_base = reverse('agent:media', kwargs={'slug': agent.slug})
    for m in paged:
        m['detail_url'] = reverse('agent:memory_detail', kwargs={'slug': agent.slug, 'tracking_code': m['tracking_code']})
        if m.get('file_id'):
            m['media_stream_url'] = f"{media_base}?file_id={m['file_id']}&media_type={m['media_type']}"
            m['media_download_url'] = f"{media_base}?file_id={m['file_id']}&media_type={m['media_type']}&download=1&code={m['tracking_code']}"
        else:
            m['media_stream_url'] = ''
            m['media_download_url'] = ''

    return JsonResponse({
        'ok': True,
        'total_filtered': len(filtered),
        'pagination': pagination,
        'stats': adapted['stats'],
        'stories': paged,
        'winners': adapted['winners'],
    })


@require_GET
def memory_detail_view(request, agent, can_manage: bool, tracking_code: str):
    client = N8nAgentClient(agent)
    try:
        raw = client.fetch_dashboard(force_refresh=False)
        adapted = adapt_dashboard_payload(raw)
    except N8nClientError as exc:
        raise Http404(str(exc)) from exc

    story = next((m for m in adapted['stories'] if m['tracking_code'] == tracking_code), None)
    if not story:
        raise Http404('روایت مورد نظر یافت نشد.')

    user_stories = [m for m in adapted['stories'] if m['chat_id'] == story['chat_id']]
    media_base = reverse('agent:media', kwargs={'slug': agent.slug})

    context = {
        **_common_context(request, agent, can_manage, 'dashboard'),
        'story': story,
        'user_stories_count': len(user_stories),
        'media_stream_url': f"{media_base}?file_id={story['file_id']}&media_type={story['media_type']}" if story.get('file_id') else '',
        'media_download_url': f"{media_base}?file_id={story['file_id']}&media_type={story['media_type']}&download=1&code={story['tracking_code']}" if story.get('file_id') else '',
        'delete_url': reverse('agent:delete', kwargs={'slug': agent.slug}),
    }
    return render(request, 'product/agent/agents/revayat_meydan/story_detail.html', context)


@require_GET
def users_list_view(request, agent, can_manage: bool):
    client = N8nAgentClient(agent)
    is_ajax = request.GET.get('ajax') == '1'
    winners_param = request.GET.get('winners') == '1'
    raw_status = (request.GET.get('status') or ('winners' if winners_param else 'all')).strip().lower()
    winners_only = winners_param or raw_status == 'winners'
    default_sort = 'winner_newest' if winners_only else 'stories_desc'

    filters = {
        'q': (request.GET.get('q') or '').strip(),
        'status': 'winners' if winners_only else raw_status,
        'province': (request.GET.get('province') or 'all').strip(),
        'sort': (request.GET.get('sort') or default_sort).strip().lower(),
    }

    error_message = ''
    try:
        raw = client.fetch_dashboard(force_refresh=(request.GET.get('refresh') == '1'))
        adapted = adapt_dashboard_payload(raw)
    except N8nClientError as exc:
        if is_ajax:
            return JsonResponse({'ok': False, 'error': str(exc)}, status=502)
        error_message = str(exc)
        adapted = _empty_adapted()

    all_users = adapted['users']
    filtered_users = _apply_user_filters(all_users, filters)
    paged_users, pagination = _paginate_list(filtered_users, request.GET.get('page', 1), USERS_PER_PAGE)

    detail_base = reverse('agent:detail', kwargs={'slug': agent.slug})
    for u in paged_users:
        u['stories_url'] = f"{detail_base}?chat_id={u['chat_id']}" if u.get('stories_count', 0) > 0 else ''
        u['winner_story_url'] = (
            reverse('agent:memory_detail', kwargs={'slug': agent.slug, 'tracking_code': u['winner_tracking_code']})
            if u.get('winner_tracking_code') else ''
        )

    if is_ajax:
        return JsonResponse({
            'ok': True,
            'total': len(filtered_users),
            'total_users_count': adapted['stats']['total_users'],
            'completed_users_count': adapted['stats']['completed_users'],
            'incomplete_users_count': adapted['stats']['incomplete_users'],
            'winners_count': adapted['stats']['winners_count'],
            'winners_only': winners_only,
            'pagination': pagination,
            'users': paged_users,
        })

    used_provinces = sorted({
        p for u in all_users
        for p in (u.get('provinces') or ([u['primary_province']] if u.get('primary_province') and u['primary_province'] != '-' else []))
    })

    context = {
        **_common_context(request, agent, can_manage, 'users'),
        'stats': adapted['stats'],
        'users': paged_users,
        'pagination': pagination,
        'pagination_json': json.dumps(pagination, ensure_ascii=False),
        'total_users_count': adapted['stats']['total_users'],
        'completed_users_count': adapted['stats']['completed_users'],
        'incomplete_users_count': adapted['stats']['incomplete_users'],
        'winners_only': winners_only,
        'filters': filters,
        'provinces': used_provinces,
        'error_message': error_message,
        'users_url': reverse('agent:users', kwargs={'slug': agent.slug}),
        'export_excel_url': reverse('agent:export_excel', kwargs={'slug': agent.slug}),
        'lottery_notify_url': reverse('agent:lottery_notify', kwargs={'slug': agent.slug}),
        'lottery_delete_winner_url': reverse('agent:lottery_delete_winner', kwargs={'slug': agent.slug}),
    }
    return render(request, 'product/agent/agents/revayat_meydan/users.html', context)


@require_POST
def delete_action_view(request, agent, can_manage: bool):
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'ok': False, 'error': 'بدنه درخواست معتبر نیست.'}, status=400)

    tracking_code = (payload.get('tracking_code') or '').strip()
    if not tracking_code:
        return JsonResponse({'ok': False, 'error': 'کد پیگیری مشخص نشده است.'}, status=400)

    client = N8nAgentClient(agent)
    try:
        result = client.post_action(agent.n8n_delete_url, {'tracking_code': tracking_code})
    except N8nClientError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=502)

    return JsonResponse({'ok': True, 'data': result})


@require_GET
def media_proxy_view(request, agent, can_manage: bool):
    file_id = (request.GET.get('file_id') or '').strip()
    media_type_hint = (request.GET.get('media_type') or '').strip().lower()
    tracking_code = (request.GET.get('code') or 'media').strip()
    as_download = request.GET.get('download') == '1'

    if not file_id:
        raise Http404('شناسه فایل ارسال نشده است.')

    client = N8nAgentClient(agent)
    try:
        upstream = client.fetch_media_stream(file_id)
        raw_bytes = upstream.content
    except N8nClientError as exc:
        return HttpResponse(str(exc), status=502, content_type='text/plain; charset=utf-8')

    ct, ext = _detect_media_format(raw_bytes, upstream.headers.get('Content-Type', ''), media_type_hint)
    total_len = len(raw_bytes)
    range_header = request.headers.get('Range') or request.META.get('HTTP_RANGE')

    if range_header and range_header.startswith('bytes=') and not as_download:
        try:
            range_spec = range_header.split('=', 1)[1].split(',')[0].strip()
            start_str, end_str = range_spec.split('-', 1)
            start = int(start_str) if start_str else 0
            end = int(end_str) if end_str else total_len - 1
            start = max(0, min(start, total_len - 1))
            end = max(start, min(end, total_len - 1))
            chunk = raw_bytes[start:end + 1]
            resp = HttpResponse(chunk, status=206, content_type=ct)
            resp['Content-Range'] = f'bytes {start}-{end}/{total_len}'
            resp['Content-Length'] = str(len(chunk))
            resp['Accept-Ranges'] = 'bytes'
            resp['Cache-Control'] = 'private, max-age=600'
            return resp
        except Exception:
            pass

    resp = HttpResponse(raw_bytes, content_type=ct)
    resp['Content-Length'] = str(total_len)
    resp['Accept-Ranges'] = 'bytes'
    resp['Cache-Control'] = 'private, max-age=600'
    if as_download:
        safe_code = ''.join(ch for ch in tracking_code if ch.isalnum() or ch in ('-', '_')) or 'revayat'
        resp['Content-Disposition'] = f'attachment; filename="{safe_code}{ext}"'
    return resp


@require_GET
def export_excel_view(request, agent, can_manage: bool):
    from .excel_export import build_revayat_meydan_workbook

    client = N8nAgentClient(agent)
    try:
        raw = client.fetch_dashboard(force_refresh=True)
        adapted = adapt_dashboard_payload(raw)
    except N8nClientError as exc:
        return HttpResponse(f'خطا در دریافت داده‌ها برای اکسل: {exc}', status=502, content_type='text/plain; charset=utf-8')

    base_url = request.build_absolute_uri('/').rstrip('/')
    xlsx_bytes = build_revayat_meydan_workbook(
        agent=agent,
        stats=adapted['stats'],
        stories=adapted['stories'],
        users=adapted['users'],
        winners=adapted['winners'],
        generated_at=adapted['generated_at'],
        base_url=base_url,
    )
    resp = HttpResponse(
        xlsx_bytes,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    resp['Content-Disposition'] = f'attachment; filename="revayat-meydan-{agent.slug}.xlsx"'
    return resp


# ==============================================================================
# LOTTERY ENGINE VIEWS (Weighted by Stories, Date-Range Filter, Test-Safe Draw)
# ==============================================================================

@require_POST
def lottery_draw_view(request, agent, can_manage: bool):
    """
    قرعه‌کشی کاملاً رندوم و وزنی روی جدول روایت‌ها با قابلیت انتخاب بازه زمانی:
    امروز (today)، ۳ روز گذشته (3d)، ۷ روز گذشته (7d)، ماه گذشته (30d) یا کل بازه (all).
    این اندپوینت صرفاً انتخاب انجام می‌دهد و هیچ چیزی ذخیره نمی‌کند (حالت تست ایمن).
    """
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        payload = {}

    try:
        requested_count = int(payload.get('count', 1))
    except (TypeError, ValueError):
        requested_count = 1
    requested_count = max(1, min(50, requested_count))

    date_range = str(payload.get('date_range') or 'all').strip().lower()
    if date_range not in LOTTERY_RANGE_LABELS:
        date_range = 'all'
    date_range_label = LOTTERY_RANGE_LABELS[date_range]

    client = N8nAgentClient(agent)
    try:
        raw = client.fetch_dashboard(force_refresh=True)
        adapted = adapt_dashboard_payload(raw)
    except N8nClientError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=502)

    previous_winner_chats = {w['chat_id'] for w in adapted['winners'] if w.get('chat_id')}
    ranged_stories = filter_stories_by_date_range(adapted['stories'], date_range)

    # Count stories per user inside the chosen date range for transparency
    user_story_counts = {}
    for s in ranged_stories:
        cid = s['chat_id']
        user_story_counts[cid] = user_story_counts.get(cid, 0) + 1

    # Pool = stories inside selected range belonging to users who have NOT won previously
    pool = [s for s in ranged_stories if s.get('chat_id') and s['chat_id'] not in previous_winner_chats]
    unique_eligible_users = list({s['chat_id'] for s in pool})

    if not pool:
        return JsonResponse({
            'ok': False,
            'error': f'در بازه «{date_range_label}» هیچ روایت واجد شرایطی برای قرعه‌کشی یافت نشد (روایتی ثبت نشده یا همه شرکت‌کنندگان این بازه قبلاً برنده شده‌اند).',
        }, status=400)

    actual_count = min(requested_count, len(unique_eligible_users))
    now_iso = datetime.now(timezone.utc).isoformat()
    round_id = f"RND-{secrets.token_hex(4).upper()}"

    # Sample names for the slot-machine reel animation
    reel_names = list({s['full_name'] for s in pool if s.get('full_name')})[:40]
    secrets.SystemRandom().shuffle(reel_names)

    drawn = []
    remaining_pool = list(pool)
    for idx in range(actual_count):
        if not remaining_pool:
            break
        picked_story = secrets.choice(remaining_pool)
        win_cid = picked_story['chat_id']
        win_id = f"WIN-{secrets.token_hex(5).upper()}"

        drawn.append({
            'winner_id': win_id,
            'round_id': round_id,
            'rank': idx + 1,
            'tracking_code': picked_story['tracking_code'],
            'chat_id': win_cid,
            'full_name': picked_story['full_name'],
            'phone': picked_story['phone'],
            'masked_phone': mask_phone(picked_story['phone']),
            'province': picked_story['province'],
            'city': picked_story['city'],
            'media_type': picked_story['media_type'],
            'media_label': picked_story['media_label'],
            'user_stories_count': user_story_counts.get(win_cid, 1),
            'drawn_at': now_iso,
        })

        remaining_pool = [s for s in remaining_pool if s['chat_id'] != win_cid]

    return JsonResponse({
        'ok': True,
        'saved': False,
        'round_id': round_id,
        'date_range': date_range,
        'date_range_label': date_range_label,
        'pool_stories_count': len(pool),
        'pool_users_count': len(unique_eligible_users),
        'excluded_winners_count': len(previous_winner_chats),
        'reel_names': reel_names,
        'winners': drawn,
    })


@require_POST
def lottery_save_view(request, agent, can_manage: bool):
    """ثبت نهایی برندگان تاییدشده توسط ادمین در تاریخچه برندگان روی سرور ایجنت."""
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'ok': False, 'error': 'بدنه درخواست معتبر نیست.'}, status=400)

    winners = payload.get('winners') or []
    round_id = payload.get('round_id') or f"RND-{secrets.token_hex(4).upper()}"
    if not isinstance(winners, list) or not winners:
        return JsonResponse({'ok': False, 'error': 'لیست برندگان برای ثبت خالی است.'}, status=400)

    url = _lottery_webhook_url(agent)
    client = N8nAgentClient(agent)
    try:
        res = client.post_action(url, {
            'action': 'save_winners',
            'round_id': round_id,
            'winners': winners,
        })
    except N8nClientError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=502)

    return JsonResponse({'ok': True, 'saved': True, 'data': res})


@require_POST
def lottery_notify_view(request, agent, can_manage: bool):
    """ارسال پیام تبریک مستقیم به یک برنده در ربات بله (فقط با کلیک صریح ادمین)."""
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'ok': False, 'error': 'بدنه درخواست معتبر نیست.'}, status=400)

    winner_id = (payload.get('winner_id') or '').strip()
    chat_id = str(payload.get('chat_id') or '').strip()
    if not winner_id or not chat_id:
        return JsonResponse({'ok': False, 'error': 'شناسه برنده یا چت نامعتبر است.'}, status=400)

    url = _lottery_webhook_url(agent)
    client = N8nAgentClient(agent)
    try:
        res = client.post_action(url, {
            'action': 'notify_winner',
            'winner_id': winner_id,
            'chat_id': chat_id,
            'full_name': payload.get('full_name') or '',
            'tracking_code': payload.get('tracking_code') or '',
            'custom_message': payload.get('custom_message') or '',
        })
    except N8nClientError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=502)

    return JsonResponse({'ok': True, 'notified': True, 'data': res})


@require_POST
def lottery_delete_winner_view(request, agent, can_manage: bool):
    """حذف یک رکورد از تاریخچه برندگان."""
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'ok': False, 'error': 'بدنه درخواست معتبر نیست.'}, status=400)

    winner_id = (payload.get('winner_id') or '').strip()
    if not winner_id:
        return JsonResponse({'ok': False, 'error': 'شناسه برنده مشخص نشده است.'}, status=400)

    url = _lottery_webhook_url(agent)
    client = N8nAgentClient(agent)
    try:
        res = client.post_action(url, {
            'action': 'delete_winner',
            'winner_id': winner_id,
        })
    except N8nClientError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=502)

    return JsonResponse({'ok': True, 'deleted': True, 'data': res})
