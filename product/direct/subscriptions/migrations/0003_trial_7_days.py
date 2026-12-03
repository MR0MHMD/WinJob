# Generated manually for Phase 5 (Change free trial duration from 30 days to 7 days)

from django.db import migrations, models


def convert_trial_offers_to_7_days(apps, schema_editor):
    SubscriptionOffer = apps.get_model("subscriptions", "SubscriptionOffer")
    SubscriptionOffer.objects.filter(plan__is_trial=True, duration_days=30).update(duration_days=7)


def revert_trial_offers_to_30_days(apps, schema_editor):
    SubscriptionOffer = apps.get_model("subscriptions", "SubscriptionOffer")
    SubscriptionOffer.objects.filter(plan__is_trial=True, duration_days=7).update(duration_days=30)


class Migration(migrations.Migration):

    dependencies = [
        ("subscriptions", "0002_alter_referralcode_options_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="subscriptionoffer",
            name="duration_days",
            field=models.PositiveSmallIntegerField(
                choices=[
                    (7, "یک‌هفته‌ای؛ ۷ روز (رایگان)"),
                    (30, "یک‌ماهه؛ ۳۰ روز"),
                    (90, "سه‌ماهه؛ ۹۰ روز"),
                    (365, "سالانه؛ ۳۶۵ روز"),
                ],
                default=30,
                verbose_name="مدت",
            ),
        ),
        migrations.RunPython(convert_trial_offers_to_7_days, revert_trial_offers_to_30_days),
    ]
