import json
import os
import re
from difflib import SequenceMatcher
from uuid import uuid4

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Count, Max
from django.urls import reverse

from blog.ai_image import ImageGenerationError, generate_featured_image
from blog.ai_writer import DEFAULT_MODEL, GenerationError, generate_article, generate_auto_article
from blog.models import BlogCategory, BlogTags, Post, estimate_read_time


def _normalize_title(value):
    value = (value or "").strip().lower()
    value = value.replace("ي", "ی").replace("ك", "ک")
    value = re.sub(r"[‌\s]+", " ", value)
    value = re.sub(r"[^\w؀-ۿ ]+", "", value)
    return value.strip()


def _is_too_similar(new_title, old_titles, threshold=0.84):
    normalized = _normalize_title(new_title)
    if not normalized:
        return True
    for old in old_titles:
        old_normalized = _normalize_title(old)
        if not old_normalized:
            continue
        if normalized == old_normalized or SequenceMatcher(None, normalized, old_normalized).ratio() >= threshold:
            return True
    return False


def _unique_post_slug(base_slug):
    candidate = base_slug[:165]
    counter = 2
    while Post.objects.filter(slug=candidate).exists():
        suffix = f"-{counter}"
        candidate = f"{base_slug[: 165 - len(suffix)]}{suffix}"
        counter += 1
    return candidate


def _select_balanced_category():
    categories = list(
        BlogCategory.objects.annotate(
            generated_post_count=Count("posts"),
            last_generated_post=Max("posts__created_at"),
        )
    )
    if not categories:
        raise CommandError(
            "هیچ دسته‌بندی بلاگی وجود ندارد. ابتدا python manage.py seed_blog_categories را اجرا کنید."
        )
    categories.sort(
        key=lambda c: (
            c.generated_post_count,
            c.last_generated_post is not None,
            c.last_generated_post,
            c.pk,
        )
    )
    return categories[0]


class Command(BaseCommand):
    help = "تولید خودکار یک مقاله جامع و سئوپسند + کاور و ذخیره به‌صورت پیش‌نویس (DRAFT) در استودیوی بلاگ."

    def add_arguments(self, parser):
        parser.add_argument("--topic", help="موضوع دلخواه برای تولید مقاله")
        parser.add_argument("--category-id", type=int, help="شناسه دسته‌بندی مشخص")
        parser.add_argument("--model", default=None, help="شناسه مدل هوش مصنوعی")
        parser.add_argument("--no-image", action="store_true", help="عدم تولید تصویر کاور")
        parser.add_argument("--list-categories", action="store_true", help="نمایش فهرست دسته‌بندی‌ها")

    def handle(self, *args, **options):
        if options["list_categories"]:
            for cat in BlogCategory.objects.order_by("order", "pk"):
                self.stdout.write(f"{cat.pk}: {cat.name} ({cat.slug})")
            return

        if options["category_id"] is not None:
            category = BlogCategory.objects.filter(pk=options["category_id"]).first()
            if category is None:
                raise CommandError("دسته‌بندی انتخابی پیدا نشد.")
        else:
            category = _select_balanced_category()

        api_key = getattr(settings, "CHABOKAN_API_KEY", "") or os.environ.get("CHABOKAN_API_KEY", "")
        if not api_key:
            raise CommandError("متغیر CHABOKAN_API_KEY تنظیم نشده است.")

        model = options["model"] or DEFAULT_MODEL
        recent_global_titles = list(Post.objects.order_by("-created_at").values_list("title", flat=True)[:35])
        recent_category_titles = list(
            Post.objects.filter(category=category).order_by("-created_at").values_list("title", flat=True)[:20]
        )

        topic_override = (options["topic"] or "").strip()
        self.stdout.write(f"Category selected: {category.pk} | {category.name}")
        self.stdout.write("Generating comprehensive article (1200-1700 words)...")

        try:
            if topic_override:
                if not 5 <= len(topic_override) <= 500:
                    raise CommandError("موضوع --topic باید بین ۵ تا ۵۰۰ کاراکتر باشد.")
                article, usage = generate_article(topic_override, api_key, model)
            else:
                article, usage = generate_auto_article(
                    category.name,
                    recent_category_titles,
                    recent_global_titles,
                    api_key,
                    model,
                )
        except GenerationError as exc:
            raise CommandError(str(exc)) from None

        if _is_too_similar(article["title"], recent_global_titles):
            raise CommandError("عنوان تولیدشده بیش از حد شبیه مقالات اخیر است؛ پیش‌نویس ذخیره نشد.")

        self.stdout.write("Usage: " + json.dumps(usage, ensure_ascii=False))

        image_bytes = None
        image_ext = "webp"
        image_error = None
        if not options["no_image"]:
            self.stdout.write("Generating 16:9 cover image via Cloudflare FLUX...")
            try:
                image_bytes, image_ext = generate_featured_image(
                    article["visual_concept"],
                    os.environ.get("CLOUDFLARE_ACCOUNT_ID", ""),
                    os.environ.get("CLOUDFLARE_API_TOKEN", ""),
                    os.environ.get("BLOG_IMAGE_STEPS", "6"),
                )
            except ImageGenerationError as exc:
                image_error = str(exc)
                self.stderr.write(self.style.WARNING(f"Cover image skipped (draft still saved): {image_error}"))

        with transaction.atomic():
            if Post.objects.filter(title=article["title"]).exists():
                raise CommandError("مقاله‌ای با همین عنوان وجود دارد؛ ذخیره نشد.")
            unique_slug = _unique_post_slug(article["slug"])
            post = Post.objects.create(
                category=category,
                title=article["title"],
                slug=unique_slug,
                excerpt=article["excerpt"],
                meta_description=article["meta_description"],
                content=article["content"],
                status=Post.Status.DRAFT,
                read_time=estimate_read_time(article["content"]),
            )
            for tag_name in article["tags"]:
                tag = BlogTags.objects.filter(name=tag_name).first()
                if tag is None:
                    tag = BlogTags.objects.create(name=tag_name)
                post.tags.add(tag)

            if image_bytes:
                post.image.save(
                    f"cover-{uuid4().hex[:8]}.{image_ext}",
                    ContentFile(image_bytes),
                    save=True,
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"DRAFT saved: id={post.pk} | read_time={post.read_time}m | slug={post.slug} | {post.title}"
            )
        )
        self.stdout.write("Studio Edit URL: " + reverse("blog:studio_edit", args=[post.pk]))
        if image_error:
            self.stdout.write("Image warning: " + image_error)
