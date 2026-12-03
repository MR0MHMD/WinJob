from django.db import migrations, models
import django_jalali.db.models


class Migration(migrations.Migration):

    dependencies = [
        ("connections", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="instagramconnection",
            name="followers_count",
            field=models.PositiveIntegerField(blank=True, null=True, verbose_name="تعداد فالوور"),
        ),
        migrations.AddField(
            model_name="instagramconnection",
            name="media_count",
            field=models.PositiveIntegerField(blank=True, null=True, verbose_name="تعداد پست‌ها"),
        ),
        migrations.AddField(
            model_name="instagramconnection",
            name="follower_tier",
            field=models.CharField(
                blank=True,
                choices=[
                    ("economy", "اقتصادی (تا ۳۰ هزار فالوور)"),
                    ("pro", "حرفه‌ای (بالای ۳۰ هزار فالوور)"),
                ],
                default="",
                max_length=15,
                verbose_name="دسته فالوور",
            ),
        ),
        migrations.AddField(
            model_name="instagramconnection",
            name="followers_synced_at",
            field=django_jalali.db.models.jDateTimeField(
                blank=True, null=True, verbose_name="آخرین همگام‌سازی پروفایل"
            ),
        ),
    ]
