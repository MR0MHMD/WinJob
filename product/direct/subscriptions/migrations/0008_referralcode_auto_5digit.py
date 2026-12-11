from django.core.validators import RegexValidator
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("subscriptions", "0007_alter_windirectcoupon_options_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="referralcode",
            name="code",
            field=models.CharField(
                blank=True,
                help_text="در صورت خالی گذاشتن، یک کد عددی ۵ رقمی یکتا به‌صورت خودکار ساخته می‌شود.",
                max_length=40,
                unique=True,
                validators=[
                    RegexValidator(
                        "^[A-Z0-9_-]+$",
                        "کد معرف فقط می‌تواند شامل اعداد (یا حروف بزرگ انگلیسی در صورت ثبت توسط ادمین) باشد.",
                    )
                ],
                verbose_name="کد معرف",
            ),
        ),
    ]
