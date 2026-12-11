"""افزودن فیلدهای سپر ایمنی متا (حالت فالو، متن دعوت دوستانه به فالو و برچسب پیام خودکار) به پاسخ هوشمند."""

from django.db import migrations, models


def sync_existing_follow_modes(apps, schema_editor):
    Automation = apps.get_model("automations", "Automation")
    Automation.objects.filter(require_follow=True).update(follow_mode="required")


class Migration(migrations.Migration):

    dependencies = [
        ("automations", "0003_rename_windirect_a_conn_act_idx_windirect_a_connect_0a04b8_idx_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="automation",
            name="follow_mode",
            field=models.CharField(
                choices=[
                    ("none", "بدون پیام فالو (ارسال مستقیم)"),
                    ("invite", "دعوت به فالو (پیشنهادی و ایمن)"),
                    ("required", "فالو اجباری (ریسک بالا)"),
                ],
                default="none",
                max_length=12,
                verbose_name="حالت فالو",
            ),
        ),
        migrations.AddField(
            model_name="automation",
            name="follow_invite_text",
            field=models.TextField(
                blank=True,
                default="",
                help_text="در حالت «دعوت به فالو»، بدون شرط و قفل به انتهای پیام دایرکت اضافه می‌شود.",
                max_length=300,
                verbose_name="متن دعوت دوستانه به فالو",
            ),
        ),
        migrations.AddField(
            model_name="automation",
            name="append_auto_label",
            field=models.BooleanField(
                default=False,
                help_text="درج عبارت کوتاه «(پیام خودکار 🤖)» در انتهای پیام دایرکت برای شفاف‌سازی طبق قوانین متا.",
                verbose_name="درج برچسب «(پیام خودکار 🤖)»",
            ),
        ),
        migrations.RunPython(sync_existing_follow_modes, migrations.RunPython.noop),
    ]
