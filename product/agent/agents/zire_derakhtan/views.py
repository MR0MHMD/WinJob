import json
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from product.agent.client import N8nAgentClient, N8nClientError
from product.agent.permissions import get_accessible_agents, is_agent_super_admin
from .adapter import adapt_dashboard_payload


VALID_REVIEW_STATUSES = {'new', 'approved', 'rejected'}


def _detect_media_format(raw_bytes: bytes, upstream_ct: str, media_type_hint: str) -> tuple[str, str]:
    """
    تشخیص دقیق Content-Type و پسوند فایل از روی Magic Bytes، هدر سرور و نوع مدیا
    تا دانلود فایل هیچ‌وقت بدون پسوند یا خراب نباشد و پلیر صوت/ویدیو روان پخش کند.
    """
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
        'image/jpeg': '.jpg',
        'image/png': '.png',
        'image/webp': '.webp',
        'audio/ogg': '.ogg',
        'audio/mpeg': '.mp3',
        'audio/mp4': '.m4a',
        'audio/wav': '.wav',
        'video/mp4': '.mp4',
        'video/webm': '.webm',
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


IRAN_PROVINCES = [
    'آذربایجان شرقی', 'آذربایجان غربی', 'اردبیل', 'اصفهان', 'البرز', 'ایلام',
    'بوشهر', 'تهران', 'چهارمحال و بختیاری', 'خراسان جنوبی', 'خراسان رضوی', 'خراسان شمالی',
    'خوزستان', 'زنجان', 'سمنان', 'سیستان و بلوچستان', 'فارس', 'قزوین', 'قم',
    'کردستان', 'کرمان', 'کرمانشاه', 'کهگیلویه و بویراحمد', 'گلستان', 'گیلان',
    'لرستان', 'مازندران', 'مرکزی', 'هرمزگان', 'همدان', 'یزد',
]

DEFAULT_CATEGORIES = [
    'خانه و خانواده', 'کوچه، شهر و همدلی', 'مقاومت و ایثار', 'ترس، امید و زندگی', 'سایر روایت‌ها',
]


def _apply_local_filters(memories: list, filters: dict) -> list:
    status = filters.get('status', 'all')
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
    for m in memories:
        if status and status != 'all' and m.get('review_status') != status:
            continue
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
            hay = f"{m.get('tracking_code','')} {m.get('full_name','')} {m.get('phone','')} {m.get('province','')} {m.get('city','')} {m.get('text_or_caption','')} {m.get('ai_category','')} {m.get('ai_summary','')}".lower()
            if q not in hay:
                continue
        out.append(m)
    sort_by = filters.get('sort', 'newest')
    if sort_by == 'score_desc':
        out.sort(key=lambda x: (int(x.get('ai_score') or 0), str(x.get('created_at') or '')), reverse=True)
    return out


def _empty_adapted():
    return {
        'generated_at': '-',
        'stats': {
            'total_users': 0, 'registered_users': 0, 'total_memories': 0,
            'filtered_count': 0, 'avg_ai_score': 0, 'high_score_count': 0,
            'text_count': 0, 'voice_count': 0, 'photo_count': 0, 'video_count': 0,
            'new_count': 0, 'approved_count': 0, 'rejected_count': 0,
        },
        'chart_series': {'7d': {'labels': [], 'total': [], 'approved': []}},
        'facets': {'categories': [], 'provinces': []},
        'users': [],
        'memories': [],
    }


def dashboard_view(request, agent, can_manage: bool):
    client = N8nAgentClient(agent)
    force_refresh = request.GET.get('refresh') == '1'

    filters = {
        'status': request.GET.get('status', 'all').strip(),
        'media_type': request.GET.get('media_type', 'all').strip(),
        'category': request.GET.get('category', 'all').strip(),
        'province': request.GET.get('province', 'all').strip(),
        'min_score': request.GET.get('min_score', '').strip(),
        'sort': request.GET.get('sort', 'newest').strip(),
        'chat_id': request.GET.get('chat_id', '').strip(),
        'q': request.GET.get('q', '').strip(),
    }

    api_error = None
    adapted = _empty_adapted()
    try:
        raw_data = client.fetch_dashboard(force_refresh=force_refresh)
        adapted = adapt_dashboard_payload(raw_data)
    except N8nClientError as exc:
        api_error = str(exc)

    filtered_memories = _apply_local_filters(adapted['memories'], filters)

    context = {
        'agent': agent,
        'can_manage': can_manage,
        'is_agent_super_admin': is_agent_super_admin(request.user),
        'accessible_agents': list(get_accessible_agents(request.user)),
        'stats': adapted['stats'],
        'memories': filtered_memories,
        'chart_series_json': json.dumps(adapted['chart_series'], ensure_ascii=False),
        'media_donut_json': json.dumps([
            adapted['stats']['text_count'],
            adapted['stats']['voice_count'],
            adapted['stats']['photo_count'],
            adapted['stats']['video_count'],
        ]),
        'generated_at': adapted['generated_at'],
        'filters': filters,
        'categories_list': sorted(set(DEFAULT_CATEGORIES + (adapted.get('facets', {}).get('categories') or []))),
        'provinces_list': IRAN_PROVINCES,
        'api_error': api_error,
        'active_subpage': 'dashboard',
        'noindex': True,
    }
    return render(request, 'product/agent/agents/zire_derakhtan/dashboard.html', context)


@require_GET
def memories_api_view(request, agent, can_manage: bool):
    """اندپوینت AJAX برای فیلتر زنده و سوییچ آنی بین حالت کارتی و جدولی بدون ریلود."""
    client = N8nAgentClient(agent)
    force_refresh = request.GET.get('refresh') == '1'
    filters = {
        'status': request.GET.get('status', 'all').strip(),
        'media_type': request.GET.get('media_type', 'all').strip(),
        'category': request.GET.get('category', 'all').strip(),
        'province': request.GET.get('province', 'all').strip(),
        'min_score': request.GET.get('min_score', '').strip(),
        'sort': request.GET.get('sort', 'newest').strip(),
        'chat_id': request.GET.get('chat_id', '').strip(),
        'q': request.GET.get('q', '').strip(),
    }

    try:
        raw_data = client.fetch_dashboard(force_refresh=force_refresh)
        adapted = adapt_dashboard_payload(raw_data)
    except N8nClientError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=502)

    filtered = _apply_local_filters(adapted['memories'], filters)
    for m in filtered:
        m['detail_url'] = reverse('agent:memory_detail', kwargs={'slug': agent.slug, 'tracking_code': m['tracking_code']})

    return JsonResponse({
        'ok': True,
        'generated_at': adapted['generated_at'],
        'stats': adapted['stats'],
        'memories': filtered,
        'can_manage': can_manage,
    })


def memory_detail_view(request, agent, can_manage: bool, tracking_code: str):
    """صفحه اختصاصی جزئیات کامل یک خاطره با پلیر اختصاصی صوت/ویدیو."""
    client = N8nAgentClient(agent)
    try:
        raw_data = client.fetch_dashboard(force_refresh=request.GET.get('refresh') == '1')
        adapted = adapt_dashboard_payload(raw_data)
    except N8nClientError as exc:
        raise Http404(str(exc)) from exc

    memory = next((m for m in adapted['memories'] if m.get('tracking_code') == tracking_code), None)
    if not memory:
        raise Http404('خاطره مورد نظر پیدا نشد یا حذف شده است.')

    sender_memories = [
        m for m in adapted['memories']
        if str(m.get('chat_id')) == str(memory.get('chat_id')) and m.get('tracking_code') != tracking_code
    ]

    context = {
        'agent': agent,
        'can_manage': can_manage,
        'is_agent_super_admin': is_agent_super_admin(request.user),
        'accessible_agents': list(get_accessible_agents(request.user)),
        'memory': memory,
        'sender_memories': sender_memories,
        'active_subpage': 'dashboard',
        'noindex': True,
    }
    return render(request, 'product/agent/agents/zire_derakhtan/memory_detail.html', context)


def users_list_view(request, agent, can_manage: bool):
    """صفحه لیست کاربران مشارکت‌کننده و تعداد خاطرات هر کاربر."""
    client = N8nAgentClient(agent)
    api_error = None
    adapted = _empty_adapted()
    try:
        raw_data = client.fetch_dashboard(force_refresh=request.GET.get('refresh') == '1')
        adapted = adapt_dashboard_payload(raw_data)
    except N8nClientError as exc:
        api_error = str(exc)

    context = {
        'agent': agent,
        'can_manage': can_manage,
        'is_agent_super_admin': is_agent_super_admin(request.user),
        'accessible_agents': list(get_accessible_agents(request.user)),
        'stats': adapted['stats'],
        'users_list': adapted['users'],
        'generated_at': adapted['generated_at'],
        'api_error': api_error,
        'active_subpage': 'users',
        'noindex': True,
    }
    return render(request, 'product/agent/agents/zire_derakhtan/users.html', context)


@require_POST
def review_action_view(request, agent, can_manage: bool):
    try:
        body = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'ok': False, 'error': 'بدنه درخواست نامعتبر است.'}, status=400)

    tracking_code = str(body.get('tracking_code') or '').strip()
    review_status = str(body.get('review_status') or '').strip()

    if not tracking_code or review_status not in VALID_REVIEW_STATUSES:
        return JsonResponse({'ok': False, 'error': 'کد پیگیری یا وضعیت نامعتبر است.'}, status=400)

    client = N8nAgentClient(agent)
    try:
        result = client.post_action(
            agent.n8n_review_url,
            {'tracking_code': tracking_code, 'review_status': review_status},
        )
        return JsonResponse({'ok': True, 'data': result})
    except N8nClientError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=502)


@require_POST
def delete_action_view(request, agent, can_manage: bool):
    try:
        body = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'ok': False, 'error': 'بدنه درخواست نامعتبر است.'}, status=400)

    tracking_code = str(body.get('tracking_code') or '').strip()
    if not tracking_code:
        return JsonResponse({'ok': False, 'error': 'کد پیگیری ارسال نشده است.'}, status=400)

    client = N8nAgentClient(agent)
    try:
        result = client.post_action(agent.n8n_delete_url, {'tracking_code': tracking_code})
        return JsonResponse({'ok': True, 'data': result})
    except N8nClientError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=502)


@require_GET
def media_proxy_view(request, agent, can_manage: bool):
    """
    پروکسی امن مدیا با تشخیص دقیق پسوند و پشتیبانی کامل از HTTP Range (برای Seek در پلیر صوت/ویدیو)
    و جلوگیری از دانلود پاسخ‌های خطای JSON به جای فایل واقعی.
    """
    file_id = request.GET.get('file_id', '').strip()
    media_type_hint = request.GET.get('media_type', '').strip().lower()
    tracking = request.GET.get('tracking', '').strip() or file_id[:12]
    download = request.GET.get('download') == '1'

    if not file_id:
        return HttpResponse('file_id الزامی است.', status=400)

    client = N8nAgentClient(agent)
    try:
        upstream = client.fetch_media_stream(file_id)
        raw_bytes = upstream.content
    except N8nClientError as exc:
        return HttpResponse(str(exc), status=502)

    upstream_ct = upstream.headers.get('Content-Type', '')

    # محافظت در برابر دانلود JSON خطای سرور یا بله به‌جای فایل واقعی
    if not raw_bytes or ('application/json' in upstream_ct.lower() and raw_bytes.lstrip().startswith(b'{')):
        return HttpResponse('فایل مدیا از سرور بله دریافت نشد. لطفاً تنظیمات اتصال رسانه در سرور را بررسی کنید.', status=502)

    content_type, ext = _detect_media_format(raw_bytes, upstream_ct, media_type_hint)
    total_len = len(raw_bytes)

    # پشتیبانی از HTTP Range برای جلو/عقب بردن روان پلیر صوتی و ویدیویی
    range_header = request.headers.get('Range') or request.META.get('HTTP_RANGE')
    if range_header and not download and range_header.startswith('bytes='):
        try:
            range_spec = range_header.replace('bytes=', '').split(',')[0]
            start_s, end_s = range_spec.split('-')
            start = int(start_s) if start_s else 0
            end = int(end_s) if end_s else total_len - 1
            end = min(end, total_len - 1)
            chunk = raw_bytes[start:end + 1]
            resp = HttpResponse(chunk, status=206, content_type=content_type)
            resp['Content-Range'] = f'bytes {start}-{end}/{total_len}'
            resp['Accept-Ranges'] = 'bytes'
            resp['Content-Length'] = str(len(chunk))
            return resp
        except Exception:
            pass

    response = HttpResponse(raw_bytes, content_type=content_type)
    response['Content-Length'] = str(total_len)
    response['Accept-Ranges'] = 'bytes'
    safe_name = ''.join(ch for ch in tracking if ch.isalnum() or ch in ('-', '_')) or 'memory'
    if download:
        response['Content-Disposition'] = f'attachment; filename="{safe_name}{ext}"'
    else:
        response['Content-Disposition'] = f'inline; filename="{safe_name}{ext}"'
    return response


@require_GET
def export_excel_view(request, agent, can_manage: bool):
    """خروجی اکسل ۳ شیتی حرفه‌ای (اطلاعات کلی، خاطرات فیلترشده، کاربران) همراه با لینک مستقیم صفحات وینجاب."""
    from .excel_export import build_zire_derakhtan_workbook

    client = N8nAgentClient(agent)
    filters = {
        'status': request.GET.get('status', 'all').strip(),
        'media_type': request.GET.get('media_type', 'all').strip(),
        'category': request.GET.get('category', 'all').strip(),
        'province': request.GET.get('province', 'all').strip(),
        'min_score': request.GET.get('min_score', '').strip(),
        'sort': request.GET.get('sort', 'newest').strip(),
        'chat_id': request.GET.get('chat_id', '').strip(),
        'q': request.GET.get('q', '').strip(),
    }

    try:
        raw_data = client.fetch_dashboard(force_refresh=request.GET.get('refresh') == '1')
        adapted = adapt_dashboard_payload(raw_data)
    except N8nClientError as exc:
        return HttpResponse(str(exc), status=502)

    filtered_memories = _apply_local_filters(adapted['memories'], filters)
    base_url = request.build_absolute_uri('/').rstrip('/')

    try:
        xlsx_bytes = build_zire_derakhtan_workbook(
            agent=agent,
            stats=adapted['stats'],
            memories=filtered_memories,
            users=adapted['users'],
            generated_at=adapted['generated_at'],
            base_url=base_url,
        )
    except ImportError:
        return HttpResponse('کتابخانه openpyxl روی سرور نصب نیست. لطفاً دستور pip install openpyxl را اجرا کنید.', status=500)

    resp = HttpResponse(
        xlsx_bytes,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    resp['Content-Disposition'] = f'attachment; filename="{agent.slug}-report.xlsx"'
    return resp
