import re
import secrets

from django.core.validators import RegexValidator
from django.db import migrations, models


FIVE_DIGIT_RE = re.compile(r"^\d{5}$")


def convert_existing_referral_codes(apps, schema_editor):
    """تبدیل تمامی کدهای معرف قدیمی (غیر ۵ رقمی یا دارای حروف) به کدهای عددی ۵ رقمی تصادفی یکتا."""
    ReferralCode = apps.get_model("subscriptions", "ReferralCode")
    all_rows = list(ReferralCode.objects.all().order_by("pk"))
    used_codes = {r.code for r in all_rows if r.code and FIVE_DIGIT_RE.match(r.code)}

    for row in all_rows:
        if row.code and FIVE_DIGIT_RE.match(row.code):
            continue
        for _ in range(500):
            candidate = str(secrets.randbelow(90000) + 10000)
            if candidate not in used_codes:
                used_codes.add(candidate)
                row.code = candidate
                row.save(update_fields=["code"])
                break


class Migration(migrations.Migration):

    dependencies = [
        ("subscriptions", "0008_referralcode_auto_5digit"),
    ]

    operations = [
        migrations.RunPython(convert_existing_referral_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="referralcode",
            name="code",
            field=models.CharField(
                blank=True,
                help_text="دقیقاً ۵ رقم عددی؛ در صورت خالی گذاشتن، به‌صورت خودکار ساخته می‌شود.",
                max_length=5,
                unique=True,
                validators=[
                    RegexValidator(
                        "^\d{5}$",
                        "کد معرف باید دقیقاً یک عدد ۵ رقمی (مثلاً 48291) باشد.",
                    )
                ],
                verbose_name="کد معرف",
            ),
        ),
    ]
