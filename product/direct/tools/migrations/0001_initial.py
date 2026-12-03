# Generated clean initial migration for windirect.tools (Showcase + ConversationForm)

import django.core.validators
import django.db.models.deletion
import django_jalali.db.models
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("connections", "0001_initial"),
        ("automations", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Showcase",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, verbose_name="نام")),
                ("is_active", models.BooleanField(default=True, verbose_name="فعال")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")),
                ("updated_at", django_jalali.db.models.jDateTimeField(auto_now=True, verbose_name="تاریخ ویرایش")),
                ("connection", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="%(class)ss", to="connections.instagramconnection", verbose_name="حساب اینستاگرام")),
            ],
            options={
                "verbose_name": "ویترین",
                "verbose_name_plural": "ویترین‌ها",
                "db_table": "windirect_showcase",
                "ordering": ["-created_at"],
                "abstract": False,
            },
        ),
        migrations.CreateModel(
            name="ShowcaseCard",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=80, verbose_name="عنوان کارت")),
                ("subtitle", models.CharField(blank=True, default="", max_length=80, verbose_name="توضیحات")),
                ("image_url", models.URLField(blank=True, default="", help_text="نشانی عمومی تصویر محصول (اختیاری در صورت آپلود ابری)", max_length=1000, validators=[django.core.validators.URLValidator(schemes=["https", "http"])], verbose_name="پیوند تصویر")),
                ("buttons", models.JSONField(blank=True, default=list, help_text="حداکثر ۳ دکمه با عنوان و لینک یا حالت تعاملی.", verbose_name="دکمه‌های کارت")),
                ("button_title", models.CharField(blank=True, default="", max_length=20, verbose_name="عنوان دکمه (سازگاری)")),
                ("button_url", models.URLField(blank=True, default="", max_length=1000, validators=[django.core.validators.URLValidator(schemes=["https", "http"])], verbose_name="پیوند دکمه (سازگاری)")),
                ("position", models.PositiveSmallIntegerField(default=1, validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(100)], verbose_name="ترتیب نمایش")),
                ("media_upload", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="showcase_cards", to="automations.mediaupload", verbose_name="تصویر آپلودشده")),
                ("showcase", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="cards", to="tools.showcase", verbose_name="ویترین")),
            ],
            options={
                "verbose_name": "کارت ویترین",
                "verbose_name_plural": "کارت‌های ویترین",
                "db_table": "windirect_showcasecard",
                "ordering": ["position", "pk"],
            },
        ),
        migrations.CreateModel(
            name="ConversationForm",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, verbose_name="نام")),
                ("is_active", models.BooleanField(default=True, verbose_name="فعال")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")),
                ("updated_at", django_jalali.db.models.jDateTimeField(auto_now=True, verbose_name="تاریخ ویرایش")),
                ("completion_text", models.TextField(default="پاسخ‌های شما با موفقیت ثبت شد. همکاران ما با شما تماس می‌گیرند.", max_length=1000, verbose_name="پیام پایان فرم")),
                ("cancel_keyword", models.CharField(default="لغو", max_length=50, verbose_name="کلمهٔ لغو فرم")),
                ("save_incomplete", models.BooleanField(default=False, help_text="اگر غیرفعال باشد، پاسخ‌های میانی در کش موقت نگه داشته می‌شوند و فقط پس از تکمیل فرم در دیتابیس ثبت می‌گردند.", verbose_name="ذخیره پاسخ‌نامه‌های ناقص")),
                ("duplicate_policy", models.CharField(choices=[("new_record", "ثبت رکورد جدید"), ("overwrite", "ویرایش و جایگزینی رکورد قبلی"), ("block", "جلوگیری از ثبت مجدد")], default="new_record", max_length=20, verbose_name="رفتار هنگام تکمیل مجدد توسط همان کاربر")),
                ("already_submitted_text", models.CharField(blank=True, default="شما قبلاً این فرم را تکمیل کرده‌اید.", max_length=500, verbose_name="پیام تکرار غیرمجاز")),
                ("session_timeout_minutes", models.PositiveSmallIntegerField(choices=[(15, "۱۵ دقیقه"), (30, "۳۰ دقیقه"), (60, "۱ ساعت"), (360, "۶ ساعت"), (1440, "۲۴ ساعت")], default=60, verbose_name="مهلت تکمیل فرم (دقیقه)")),
                ("connection", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="%(class)ss", to="connections.instagramconnection", verbose_name="حساب اینستاگرام")),
            ],
            options={
                "verbose_name": "فرم مکالمه‌ای",
                "verbose_name_plural": "فرم‌های مکالمه‌ای",
                "db_table": "windirect_conversationform",
                "ordering": ["-created_at"],
                "abstract": False,
            },
        ),
        migrations.CreateModel(
            name="FormQuestion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("prompt", models.CharField(max_length=500, verbose_name="متن سؤال")),
                ("kind", models.CharField(choices=[("text", "متن"), ("number", "عدد صحیح"), ("email", "ایمیل"), ("phone", "شماره همراه ایران"), ("choice", "انتخاب از گزینه‌ها")], default="text", max_length=15, verbose_name="نوع پاسخ")),
                ("options", models.TextField(blank=True, help_text="فقط برای سؤال انتخابی؛ هر گزینه در یک خط (۲ تا ۱۰ گزینه).", max_length=1000, verbose_name="گزینه‌ها")),
                ("position", models.PositiveSmallIntegerField(default=1, validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(100)], verbose_name="ترتیب")),
                ("form", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="questions", to="tools.conversationform", verbose_name="فرم")),
            ],
            options={
                "verbose_name": "سؤال فرم",
                "verbose_name_plural": "سؤال‌های فرم",
                "db_table": "windirect_formquestion",
                "ordering": ["position", "pk"],
            },
        ),
        migrations.CreateModel(
            name="FormSubmission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("sender_id", models.CharField(max_length=100, verbose_name="شناسه فرستنده")),
                ("sender_username", models.CharField(blank=True, max_length=100, verbose_name="نام کاربری")),
                ("status", models.CharField(choices=[("active", "در حال تکمیل"), ("completed", "تکمیل‌شده"), ("cancelled", "لغوشده")], default="active", max_length=15, verbose_name="وضعیت")),
                ("schema", models.JSONField(default=dict, verbose_name="ساختار سؤال‌ها در زمان شروع")),
                ("answers", models.JSONField(default=list, verbose_name="پاسخ‌ها")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ شروع")),
                ("completed_at", django_jalali.db.models.jDateTimeField(blank=True, null=True, verbose_name="تاریخ تکمیل")),
                ("connection", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="form_submissions", to="connections.instagramconnection", verbose_name="حساب اینستاگرام")),
                ("form", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="submissions", to="tools.conversationform", verbose_name="فرم")),
            ],
            options={
                "verbose_name": "پاسخ‌نامه",
                "verbose_name_plural": "پاسخ‌نامه‌ها",
                "db_table": "windirect_formsubmission",
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["connection", "sender_id", "status"], name="windirect_f_conn_snd_idx"),
                    models.Index(fields=["form", "status"], name="windirect_f_form_st_idx"),
                ],
            },
        ),
    ]
