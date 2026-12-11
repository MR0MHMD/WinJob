import json
import os

from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.core.paginator import Paginator
from django.db.models import Count, F, Prefetch, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import PostCommentForm, StudioMediaUploadForm, StudioPostForm
from .models import BlogCategory, BlogTags, Post, PostComments, PostMedia, estimate_read_time, strip_markdown_plain
from .templatetags.blog_tags import render_safe_markdown


def _is_superuser(user):
    return bool(user and user.is_authenticated and user.is_active and user.is_superuser)


superuser_required = user_passes_test(_is_superuser)


def _parse_tags_payload(raw_payload: str) -> list[str]:
    """استخراج لیست تمیز و بدون تکرار نام برچسب‌ها از JSON یا رشته جداشده با ویرگول."""
    raw = (raw_payload or "").strip()
    if not raw:
        return []
    items = []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            items = [str(x or "").strip() for x in parsed]
    except Exception:
        items = [t.strip() for t in raw.replace("،", ",").split(",")]

    cleaned = []
    seen = set()
    for name in items:
        normalized = " ".join(name.lstrip("#").split())[:100]
        if not normalized:
            continue
        key = normalized.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(normalized)
        if len(cleaned) >= 20:
            break
    return cleaned


def _serialize_media(media: PostMedia, fallback_title: str = "") -> dict:
    ext = os.path.splitext(media.filename or "")[1].lstrip(".").upper() or "IMG"
    size_kb = 0
    try:
        if media.file and media.file.size:
            size_kb = max(1, round(media.file.size / 1024))
    except Exception:
        size_kb = 0
    return {
        "id": media.pk,
        "url": media.file.url if media.file else "",
        "filename": media.filename,
        "ext": ext,
        "size_kb": size_kb,
        "alt_text": media.alt_text or fallback_title or "تصویر مقاله",
        "markdown": media.markdown_snippet,
        "delete_url": reverse("blog:studio_media_delete", args=[media.pk]),
    }


def post_list(request):
    query = (request.GET.get("q") or "").strip()
    category_slug = (request.GET.get("category") or "").strip()
    tag_slug = (request.GET.get("tag") or "").strip()
    sort_by = (request.GET.get("sort") or "latest").strip()

    posts_qs = (
        Post.published.select_related("category")
        .prefetch_related("tags")
        .annotate(active_comments_count=Count("comments", filter=Q(comments__is_active=True)))
    )

    active_category = None
    active_tag = None

    if category_slug:
        active_category = BlogCategory.objects.filter(slug=category_slug).first()
        if active_category:
            posts_qs = posts_qs.filter(category=active_category)

    if tag_slug:
        active_tag = BlogTags.objects.filter(slug=tag_slug).first()
        if active_tag:
            posts_qs = posts_qs.filter(tags=active_tag)

    if query:
        posts_qs = posts_qs.filter(
            Q(title__icontains=query)
            | Q(excerpt__icontains=query)
            | Q(content__icontains=query)
            | Q(tags__name__icontains=query)
        ).distinct()

    if sort_by == "popular":
        posts_qs = posts_qs.order_by("-views_count", "-created_at")
    elif sort_by == "discussed":
        posts_qs = posts_qs.order_by("-active_comments_count", "-created_at")
    elif sort_by == "oldest":
        posts_qs = posts_qs.order_by("created_at")
    else:
        sort_by = "latest"
        posts_qs = posts_qs.order_by("-created_at")

    is_filtered = bool(query or active_category or active_tag or sort_by != "latest")
    page_number = request.GET.get("page") or "1"
    featured_post = None

    if not is_filtered and str(page_number) == "1":
        featured_post = (
            Post.published.select_related("category")
            .prefetch_related("tags")
            .annotate(active_comments_count=Count("comments", filter=Q(comments__is_active=True)))
            .filter(is_featured=True)
            .order_by("-created_at")
            .first()
        )
        if not featured_post:
            featured_post = posts_qs.first()
        if featured_post:
            posts_qs = posts_qs.exclude(pk=featured_post.pk)

    paginator = Paginator(posts_qs, 9)
    page_obj = paginator.get_page(page_number)

    categories = BlogCategory.objects.annotate(
        published_count=Count("posts", filter=Q(posts__status=Post.Status.PUBLISHED))
    ).order_by("order", "id")

    popular_tags = (
        BlogTags.objects.annotate(
            published_count=Count("posts", filter=Q(posts__status=Post.Status.PUBLISHED))
        )
        .filter(published_count__gt=0)
        .order_by("-published_count", "name")[:16]
    )

    context = {
        "featured_post": featured_post,
        "page_obj": page_obj,
        "posts": page_obj.object_list,
        "categories": categories,
        "popular_tags": popular_tags,
        "active_category": active_category,
        "active_tag": active_tag,
        "query": query,
        "sort_by": sort_by,
        "is_filtered": is_filtered,
        "total_published": Post.published.count(),
    }
    return render(request, "blog/pages/post_list.html", context)


def post_detail(request, id, slug):
    base_qs = Post.objects if _is_superuser(request.user) else Post.published
    post = get_object_or_404(
        base_qs.select_related("category").prefetch_related("tags"),
        id=id,
        slug=slug,
    )

    if post.status == Post.Status.PUBLISHED:
        viewed_key = f"wj_blog_viewed_{post.pk}"
        if not request.session.get(viewed_key):
            Post.objects.filter(pk=post.pk).update(views_count=F("views_count") + 1)
            post.views_count = (post.views_count or 0) + 1
            request.session[viewed_key] = True

    active_replies = Prefetch(
        "replies",
        queryset=PostComments.objects.filter(is_active=True).select_related("user").order_by("created_at"),
    )
    comments = (
        post.comments.filter(parent_comment__isnull=True, is_active=True)
        .select_related("user")
        .prefetch_related(active_replies)
        .order_by("-created_at")
    )

    related_posts = (
        list(
            Post.published.select_related("category")
            .filter(category=post.category)
            .exclude(pk=post.pk)
            .order_by("-created_at")[:3]
        )
        if post.category_id
        else []
    )

    if len(related_posts) < 3:
        exclude_ids = [post.pk] + [p.pk for p in related_posts]
        extra = list(
            Post.published.select_related("category")
            .exclude(pk__in=exclude_ids)
            .order_by("-created_at")[: 3 - len(related_posts)]
        )
        related_posts.extend(extra)

    absolute_post_url = request.build_absolute_uri(post.get_absolute_url())
    absolute_image_url = request.build_absolute_uri(post.image.url) if post.image else ""

    schema_data = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": post.title,
        "description": post.seo_description,
        "url": absolute_post_url,
        "publisher": {"@type": "Organization", "name": "وینجاب", "url": "https://winjob.ir"},
        "author": {"@type": "Organization", "name": "وینجاب", "url": "https://winjob.ir"},
    }
    if absolute_image_url:
        schema_data["image"] = absolute_image_url

    context = {
        "post": post,
        "comments": comments,
        "comments_count": post.comment_count(),
        "comment_form": PostCommentForm(),
        "related_posts": related_posts,
        "absolute_post_url": absolute_post_url,
        "absolute_image_url": absolute_image_url,
        "schema_json": json.dumps(schema_data, ensure_ascii=False),
        "is_draft_preview": post.status != Post.Status.PUBLISHED,
    }
    return render(request, "blog/pages/post_detail.html", context)


@require_POST
def post_comment(request, id, slug, parent_id=0):
    """ثبت دیدگاه فقط برای کاربران لاگین‌شده (انتشار مستقیم بدون صف تأیید)."""
    if not request.user.is_authenticated:
        return JsonResponse(
            {"ok": False, "message": "برای ثبت دیدگاه ابتدا وارد حساب کاربری خود شوید."},
            status=401,
        )

    post = get_object_or_404(Post.published, id=id, slug=slug)
    parent_comment = None
    if parent_id:
        parent_comment = get_object_or_404(
            PostComments,
            id=parent_id,
            post=post,
            is_active=True,
        )
        if parent_comment.parent_comment_id:
            parent_comment = parent_comment.parent_comment

    form = PostCommentForm(request.POST)
    if not form.is_valid():
        first_err = next(iter(form.errors.values()))[0] if form.errors else "متن دیدگاه معتبر نیست."
        return JsonResponse({"ok": False, "message": str(first_err)}, status=400)

    comment = PostComments.objects.create(
        post=post,
        user=request.user,
        content=form.cleaned_data["content"],
        parent_comment=parent_comment,
        is_active=True,
    )

    avatar_url = ""
    if getattr(request.user, "avatar", None):
        try:
            avatar_url = request.user.avatar.url
        except Exception:
            avatar_url = ""

    return JsonResponse(
        {
            "ok": True,
            "message": "دیدگاه شما با موفقیت ثبت و منتشر شد.",
            "comment": {
                "id": comment.pk,
                "parent_id": comment.parent_comment_id or 0,
                "display_name": comment.display_name,
                "avatar_url": avatar_url,
                "content": comment.content,
                "created_at": comment.created_at.strftime("%Y/%m/%d | %H:%M"),
            },
            "comments_count": post.comment_count(),
        },
        status=201,
    )


@superuser_required
def studio_list(request):
    status_filter = (request.GET.get("status") or "all").strip()
    query = (request.GET.get("q") or "").strip()

    posts_qs = (
        Post.objects.select_related("category")
        .annotate(
            active_comments_count=Count("comments", filter=Q(comments__is_active=True)),
            media_count=Count("media_files"),
        )
        .order_by("-created_at")
    )

    if status_filter in (Post.Status.DRAFT, Post.Status.PUBLISHED, Post.Status.REJECTED):
        posts_qs = posts_qs.filter(status=status_filter)
    else:
        status_filter = "all"

    if query:
        posts_qs = posts_qs.filter(
            Q(title__icontains=query) | Q(slug__icontains=query) | Q(excerpt__icontains=query)
        )

    paginator = Paginator(posts_qs, 15)
    page_obj = paginator.get_page(request.GET.get("page") or "1")

    stats = {
        "total": Post.objects.count(),
        "published": Post.objects.filter(status=Post.Status.PUBLISHED).count(),
        "drafts": Post.objects.filter(status=Post.Status.DRAFT).count(),
        "archived": Post.objects.filter(status=Post.Status.REJECTED).count(),
    }

    return render(
        request,
        "blog/studio/list.html",
        {
            "page_obj": page_obj,
            "posts": page_obj.object_list,
            "stats": stats,
            "status_filter": status_filter,
            "query": query,
        },
    )


@superuser_required
def studio_editor(request, id=None):
    post = get_object_or_404(Post.objects.prefetch_related("tags", "media_files"), id=id) if id else None

    if request.method == "POST":
        form = StudioPostForm(request.POST, request.FILES, instance=post)
        if form.is_valid():
            action = (request.POST.get("submit_action") or "").strip()
            saved_post = form.save(commit=False)
            if action == "publish":
                saved_post.status = Post.Status.PUBLISHED
            elif action == "draft":
                saved_post.status = Post.Status.DRAFT
            saved_post.save()

            tag_names = _parse_tags_payload(form.cleaned_data.get("tags_payload") or "")
            tag_objs = []
            for tag_name in tag_names:
                tag_obj = BlogTags.objects.filter(name__iexact=tag_name).first()
                if not tag_obj:
                    tag_obj = BlogTags.objects.create(name=tag_name)
                tag_objs.append(tag_obj)
            saved_post.tags.set(tag_objs)

            messages.success(
                request,
                "مقاله با موفقیت منتشر شد." if saved_post.status == Post.Status.PUBLISHED else "مقاله با موفقیت ذخیره شد.",
            )
            return redirect("blog:studio_edit", id=saved_post.pk)
        selected_tags = _parse_tags_payload(request.POST.get("tags_payload") or "")
    else:
        selected_tags = list(post.tags.values_list("name", flat=True)) if post else []
        form = StudioPostForm(
            instance=post,
            initial={"tags_payload": json.dumps(selected_tags, ensure_ascii=False)},
        )

    all_tags = list(
        BlogTags.objects.annotate(usage_count=Count("posts"))
        .order_by("-usage_count", "name")
        .values_list("name", flat=True)[:40]
    )

    media_items = [_serialize_media(m, post.title) for m in post.media_files.all()] if post else []

    return render(
        request,
        "blog/studio/editor.html",
        {
            "form": form,
            "post": post,
            "media_items": media_items,
            "all_tags": all_tags,
            "selected_tags_json": json.dumps(selected_tags, ensure_ascii=False),
            "is_edit": post is not None,
        },
    )


@superuser_required
@require_POST
def studio_toggle_status(request, id):
    post = get_object_or_404(Post, id=id)
    if post.status == Post.Status.PUBLISHED:
        post.status = Post.Status.DRAFT
        messages.info(request, f"مقاله «{post.title}» به حالت پیش‌نویس برگشت.")
    else:
        post.status = Post.Status.PUBLISHED
        messages.success(request, f"مقاله «{post.title}» منتشر شد.")
    post.save(update_fields=["status", "updated_at"])
    return redirect(request.POST.get("next") or reverse("blog:studio_list"))


@superuser_required
@require_POST
def studio_delete(request, id):
    post = get_object_or_404(Post, id=id)
    title = post.title
    post.delete()
    messages.warning(request, f"مقاله «{title}» حذف شد.")
    return redirect("blog:studio_list")


@superuser_required
@require_POST
def studio_media_upload(request, id):
    """آپلود AJAX تصویر یا گیف داخل پوشه اختصاصی اسلاگ مقاله."""
    post = get_object_or_404(Post, id=id)
    form = StudioMediaUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        first_err = next(iter(form.errors.values()))[0] if form.errors else "آپلود فایل ناموفق بود."
        return JsonResponse({"ok": False, "message": str(first_err)}, status=400)

    media = form.save(commit=False)
    media.post = post
    if not (media.alt_text or "").strip():
        uploaded_name = os.path.splitext(os.path.basename(getattr(media.file, "name", "") or ""))[0]
        clean_alt = uploaded_name.replace("-", " ").replace("_", " ").strip()
        media.alt_text = clean_alt[:180] or post.title[:180]
    media.save()

    return JsonResponse(
        {
            "ok": True,
            "media": _serialize_media(media, post.title),
        },
        status=201,
    )


@superuser_required
@require_POST
def studio_media_delete(request, media_id):
    media = get_object_or_404(PostMedia, id=media_id)
    if media.file:
        try:
            media.file.delete(save=False)
        except Exception:
            pass
    media.delete()
    return JsonResponse({"ok": True})


@superuser_required
@require_POST
def studio_preview(request):
    """پیش‌نمایش زنده مارک‌داون با همان موتور واقعی بلاگ."""
    raw_content = request.POST.get("content") or ""
    plain = strip_markdown_plain(raw_content)
    words = len(plain.split()) if plain else 0
    return JsonResponse(
        {
            "ok": True,
            "html": render_safe_markdown(raw_content),
            "words": words,
            "read_time": estimate_read_time(raw_content) if words else 1,
        }
    )
