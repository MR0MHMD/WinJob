# Generated migration adding AutomationResponseItem with FKs to tools.Showcase and tools.ConversationForm

import django.db.models.deletion
import django_jalali.db.models
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("automations", "0001_initial"),
        ("tools", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="AutomationResponseItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("position", models.PositiveSmallIntegerField(default=1, verbose_name="ترتیب ارسال")),
                ("kind", models.CharField(choices=[("text", "متن"), ("image", "تصویر"), ("video", "ویدیو"), ("audio", "صوت"), ("file", "فایل (PDF)"), ("showcase", "ویترین (کارت اسلایدی)"), ("form", "فرم هوشمند")], default="text", max_length=10, verbose_name="نوع پیام")),
                ("text", models.TextField(blank=True, default="", max_length=2000, verbose_name="متن پیام")),
                ("buttons", models.JSONField(blank=True, default=list, help_text="لیست دکمه‌ها: عنوان، لینک‌دار یا تعاملی (حداکثر ۳ دکمه).", verbose_name="دکمه‌های پیام متنی")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")),
                ("automation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="response_items", to="automations.automation", verbose_name="پاسخ هوشمند")),
                ("conversation_form", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="response_items", to="tools.conversationform", verbose_name="فرم هوشمند")),
                ("media_upload", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="response_items", to="automations.mediaupload", verbose_name="فایل مدیا")),
                ("showcase", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="response_items", to="tools.showcase", verbose_name="ویترین اسلایدی")),
            ],
            options={
                "verbose_name": "آیتم پاسخ هوشمند",
                "verbose_name_plural": "آیتم‌های پاسخ هوشمند",
                "db_table": "windirect_automationresponseitem",
                "ordering": ["position", "pk"],
            },
        ),
    ]
