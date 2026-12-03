# Generated clean initial migration for windirect.automations

import django.db.models.deletion
import django_jalali.db.models
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("connections", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="MediaUpload",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("boxapi_file_id", models.CharField(help_text="UUID فایل در فضای ابری برای حذف", max_length=100, unique=True, verbose_name="شناسه فایل ابری")),
                ("boxapi_url", models.URLField(max_length=500, verbose_name="نشانی فایل ابری")),
                ("file_name", models.CharField(max_length=255, verbose_name="نام اصلی فایل")),
                ("file_size", models.PositiveIntegerField(verbose_name="حجم فایل (بایت)")),
                ("file_kind", models.CharField(help_text="image / video / audio / file", max_length=10, verbose_name="نوع فایل")),
                ("status", models.CharField(choices=[("pending", "در انتظار"), ("attached", "متصل"), ("orphan", "یتیم — منقضی شده")], db_index=True, default="pending", max_length=20, verbose_name="وضعیت")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, db_index=True, verbose_name="تاریخ ایجاد")),
                ("attached_at", django_jalali.db.models.jDateTimeField(blank=True, null=True, verbose_name="تاریخ اتصال")),
            ],
            options={
                "verbose_name": "فایل آپلود شده",
                "verbose_name_plural": "فایل های آپلود شده",
                "db_table": "windirect_mediaupload",
                "ordering": ["-created_at"],
                "indexes": [models.Index(fields=["status", "created_at"], name="windirect_m_status_idx")],
            },
        ),
        migrations.CreateModel(
            name="Automation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150, verbose_name="نام پاسخ هوشمند")),
                ("target_type", models.CharField(choices=[("post", "پست و ریلز"), ("story", "ریپلای استوری"), ("direct", "پیام دایرکت")], default="post", max_length=10, verbose_name="نوع محرک")),
                ("post_media_id", models.CharField(blank=True, help_text="اگر خالی باشد، قانون روی همهٔ پست‌ها اعمال می‌شود.", max_length=100, verbose_name="شناسه پست انتخاب‌شده")),
                ("post_is_simulated", models.BooleanField(default=False, help_text="فیلد قدیمی جهت سازگاری؛ در نسخهٔ رسمی همیشه False است.", verbose_name="پست آزمایشی")),
                ("match_type", models.CharField(choices=[("contains", "شامل"), ("exact", "برابر"), ("any", "هر متنی (بدون نیاز به کلیدواژه)")], default="contains", max_length=10, verbose_name="نوع تطبیق")),
                ("reply_channel", models.CharField(choices=[("comment", "پاسخ در کامنت"), ("direct", "پاسخ در دایرکت"), ("both", "کامنت و دایرکت هم‌زمان")], default="direct", max_length=10, verbose_name="کانال پاسخ")),
                ("opening_prompt_text", models.TextField(blank=True, default="", help_text="برای پاسخ کامنت با بیش از یک پیام ارسال می‌شود تا چت رسمی باز شود.", max_length=500, verbose_name="متن پیام دریافت محتوا")),
                ("opening_prompt_button", models.CharField(blank=True, default="", help_text="مثلاً: دریافت محتوا", max_length=50, verbose_name="متن دکمه دریافت محتوا")),
                ("require_follow", models.BooleanField(default=False, verbose_name="فالو اجباری")),
                ("follow_prompt_text", models.TextField(blank=True, help_text="مثلاً: باید اول پیجم رو فالو کنی رفیق 🙃", max_length=500, verbose_name="متن پیام فالو")),
                ("follow_prompt_button", models.CharField(blank=True, help_text="مثلاً: فالو کردم", max_length=50, verbose_name="متن دکمه فالو")),
                ("direct_message_kind", models.CharField(blank=True, choices=[("text", "متن"), ("image", "تصویر"), ("video", "ویدیو"), ("audio", "صوت"), ("file", "فایل (PDF)"), ("showcase", "ویترین (کارت اسلایدی)"), ("form", "فرم هوشمند")], default="text", max_length=10, verbose_name="نوع محتوای دایرکت")),
                ("direct_message_text", models.TextField(blank=True, max_length=2000, verbose_name="متن دایرکت")),
                ("is_active", models.BooleanField(default=True, verbose_name="فعال")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")),
                ("updated_at", django_jalali.db.models.jDateTimeField(auto_now=True, verbose_name="تاریخ ویرایش")),
                ("connection", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="automations", to="connections.instagramconnection", verbose_name="حساب اینستاگرام")),
                ("media_upload", models.OneToOneField(blank=True, help_text="فایل آپلود شده در فضای ابری", null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="automation", to="automations.mediaupload", verbose_name="فایل مدیا")),
            ],
            options={
                "verbose_name": "پاسخ هوشمند",
                "verbose_name_plural": "پاسخ‌های هوشمند",
                "db_table": "windirect_automation",
                "ordering": ["-created_at"],
                "indexes": [models.Index(fields=["connection", "is_active", "target_type"], name="windirect_a_conn_act_idx")],
            },
        ),
        migrations.CreateModel(
            name="AutomationKeyword",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("value", models.CharField(max_length=100, verbose_name="فعال‌ساز")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")),
                ("automation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="keywords", to="automations.automation", verbose_name="پاسخ هوشمند")),
            ],
            options={
                "verbose_name": "فعال‌ساز",
                "verbose_name_plural": "فعال‌سازها",
                "db_table": "windirect_automationkeyword",
                "ordering": ["pk"],
            },
        ),
        migrations.CreateModel(
            name="CommentReplyTemplate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("text", models.TextField(max_length=1000, verbose_name="متن پاسخ کامنت")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")),
                ("automation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="comment_replies", to="automations.automation", verbose_name="پاسخ هوشمند")),
            ],
            options={
                "verbose_name": "متن پاسخ کامنت",
                "verbose_name_plural": "متن‌های پاسخ کامنت",
                "db_table": "windirect_commentreplytemplate",
                "ordering": ["pk"],
            },
        ),
        migrations.CreateModel(
            name="IncomingComment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("external_comment_id", models.CharField(max_length=100, verbose_name="شناسه کامنت")),
                ("media_id", models.CharField(max_length=100, verbose_name="شناسه پست/لایو")),
                ("text", models.TextField(max_length=2000, verbose_name="متن کامنت")),
                ("customer_id", models.CharField(blank=True, default="", max_length=100, verbose_name="شناسه کاربر کامنت‌کننده")),
                ("customer_username", models.CharField(blank=True, default="", max_length=100, verbose_name="نام کاربری کامنت‌کننده")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ دریافت")),
                ("connection", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="comment_events", to="connections.instagramconnection", verbose_name="حساب اینستاگرام")),
            ],
            options={
                "verbose_name": "رویداد کامنت",
                "verbose_name_plural": "رویدادهای کامنت",
                "db_table": "windirect_commentevent",
                "ordering": ["-created_at"],
                "constraints": [models.UniqueConstraint(fields=("connection", "external_comment_id"), name="wd_unique_comment_per_connection")],
            },
        ),
        migrations.CreateModel(
            name="IncomingDirectMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("external_message_id", models.CharField(max_length=150, verbose_name="شناسه پیام")),
                ("sender_id", models.CharField(blank=True, default="", max_length=100, verbose_name="شناسه فرستنده")),
                ("text", models.TextField(blank=True, default="", max_length=2000, verbose_name="متن پیام")),
                ("response", models.JSONField(blank=True, default=dict, verbose_name="جزئیات پاسخ")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, db_index=True, verbose_name="تاریخ دریافت")),
                ("connection", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="direct_events", to="connections.instagramconnection", verbose_name="حساب اینستاگرام")),
            ],
            options={
                "verbose_name": "رویداد دایرکت و استوری",
                "verbose_name_plural": "رویدادهای دایرکت و استوری",
                "db_table": "windirect_smartdirectevent",
                "ordering": ["-created_at"],
                "constraints": [models.UniqueConstraint(fields=("connection", "external_message_id"), name="wd_unique_smart_dm_per_conn")],
            },
        ),
        migrations.CreateModel(
            name="AutomationExecution",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("simulated", "شبیه‌سازی شده"), ("sent", "ارسال شده"), ("failed", "ناموفق"), ("follow_required", "در انتظار اقدام کاربر")], default="simulated", max_length=20, verbose_name="وضعیت اجرا")),
                ("response_payload", models.JSONField(default=dict, verbose_name="جزئیات پاسخ")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ اجرا")),
                ("automation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="executions", to="automations.automation", verbose_name="پاسخ هوشمند")),
                ("event", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="executions", to="automations.incomingcomment", verbose_name="رویداد کامنت")),
            ],
            options={
                "verbose_name": "اجرای پاسخ هوشمند",
                "verbose_name_plural": "اجراهای پاسخ هوشمند",
                "db_table": "windirect_automationexecution",
                "ordering": ["-created_at"],
                "constraints": [models.UniqueConstraint(fields=("automation", "event"), name="wd_unique_execution_per_rule_event")],
            },
        ),
    ]
