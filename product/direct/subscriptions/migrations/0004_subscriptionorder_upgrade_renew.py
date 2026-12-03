from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("subscriptions", "0003_trial_7_days"),
    ]

    operations = [
        migrations.AlterField(
            model_name="subscriptionorder",
            name="kind",
            field=models.CharField(
                choices=[
                    ("purchase", "خرید یا تمدید"),
                    ("upgrade", "ارتقا"),
                    ("upgrade_renew", "ارتقا و تمدید"),
                ],
                default="purchase",
                max_length=15,
                verbose_name="نوع سفارش",
            ),
        ),
        migrations.AlterField(
            model_name="subscriptionplan",
            name="level",
            field=models.PositiveSmallIntegerField(
                default=1,
                help_text="پایه ۱، حرفه‌ای ۲؛ کاهش سطح در طول اشتراک فعال مجاز نیست.",
                verbose_name="سطح پلن",
            ),
        ),
    ]
