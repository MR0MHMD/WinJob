import blog.models
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django_jalali.db.models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="BlogCategory",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150, unique=True, verbose_name="نام دسته‌بندی")),
                ("slug", models.SlugField(max_length=120, unique=True, verbose_name="اسلاگ")),
                ("description", models.CharField(blank=True, default="", max_length=300, verbose_name="توضیح کوتاه")),
                ("icon", models.CharField(blank=True, default="bi-journal-text", max_length=60, verbose_name="آیکون Bootstrap")),
                ("order", models.PositiveSmallIntegerField(default=0, verbose_name="ترتیب نمایش")),
            ],
            options={
                "verbose_name": "دسته‌بندی بلاگ",
                "verbose_name_plural": "دسته‌بندی‌های بلاگ",
                "ordering": ["order", "id"],
            },
        ),
        migrations.CreateModel(
            name="BlogTags",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, unique=True, verbose_name="نام برچسب")),
                ("slug", models.SlugField(max_length=120, unique=True, verbose_name="اسلاگ")),
            ],
            options={
                "verbose_name": "برچسب بلاگ",
                "verbose_name_plural": "برچسب‌های بلاگ",
                "ordering": ["name"],
            },
        ),
        migrations.CreateModel(
            name="Post",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=220, verbose_name="عنوان مقاله")),
                ("slug", models.SlugField(max_length=180, unique=True, verbose_name="اسلاگ (آدرس URL)")),
                ("excerpt", models.TextField(blank=True, default="", max_length=420, verbose_name="خلاصه کوتاه")),
                ("meta_description", models.CharField(blank=True, default="", max_length=170, verbose_name="توضیحات متا (سئو)")),
                ("content", models.TextField(verbose_name="متن مقاله (Markdown)")),
                ("image", models.ImageField(blank=True, null=True, upload_to=blog.models.post_cover_upload_to, verbose_name="تصویر کاور")),
                ("read_time", models.PositiveSmallIntegerField(default=0, help_text="اگر ۰ باشد به‌صورت خودکار از روی متن محاسبه می‌شود.", verbose_name="زمان مطالعه (دقیقه)")),
                ("views_count", models.PositiveIntegerField(default=0, verbose_name="تعداد بازدید")),
                ("is_featured", models.BooleanField(default=False, verbose_name="مقاله ویژه")),
                ("status", models.CharField(choices=[("0", "پیش‌نویس"), ("1", "منتشرشده"), ("-1", "بایگانی‌شده")], db_index=True, default="0", max_length=2, verbose_name="وضعیت انتشار")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ انتشار")),
                ("updated_at", django_jalali.db.models.jDateTimeField(auto_now=True, verbose_name="آخرین ویرایش")),
                ("category", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="posts", to="blog.blogcategory", verbose_name="دسته‌بندی")),
                ("tags", models.ManyToManyField(blank=True, related_name="posts", to="blog.blogtags", verbose_name="برچسب‌ها")),
            ],
            options={
                "verbose_name": "مقاله",
                "verbose_name_plural": "مقالات",
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="PostMedia",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("file", models.FileField(upload_to=blog.models.post_media_upload_to, verbose_name="فایل رسانه")),
                ("alt_text", models.CharField(blank=True, default="", max_length=200, verbose_name="متن جایگزین (Alt)")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ آپلود")),
                ("post", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="media_files", to="blog.post", verbose_name="مقاله")),
            ],
            options={
                "verbose_name": "رسانه مقاله",
                "verbose_name_plural": "رسانه‌های مقاله",
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="PostComments",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("content", models.TextField(max_length=1500, verbose_name="متن دیدگاه")),
                ("is_active", models.BooleanField(db_index=True, default=True, verbose_name="فعال")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")),
                ("parent_comment", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="replies", to="blog.postcomments", verbose_name="پاسخ به")),
                ("post", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="comments", to="blog.post", verbose_name="مقاله")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="post_comments", to=settings.AUTH_USER_MODEL, verbose_name="کاربر")),
            ],
            options={
                "verbose_name": "دیدگاه مقاله",
                "verbose_name_plural": "دیدگاه‌های مقاله",
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddIndex(
            model_name="post",
            index=models.Index(fields=["status", "-created_at"], name="blog_post_status_created_idx"),
        ),
        migrations.AddIndex(
            model_name="post",
            index=models.Index(fields=["is_featured", "status"], name="blog_post_featured_status_idx"),
        ),
    ]
