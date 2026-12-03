from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("payment", "0019_alter_transaction_type"),
    ]

    operations = [
        migrations.AlterField(
            model_name="withdrawalrequest",
            name="withdrawal_type",
            field=models.CharField(
                choices=[
                    ("influencer", "تسویه ناشر"),
                    ("content_team", "تسویه تیم محتوا"),
                    ("supplier", "تسویه فروشنده"),
                    ("affiliate", "تسویه بازاریابی وین دایرکت"),
                    ("management", "تسویه مدیریت وینجاب"),
                ],
                max_length=20,
                verbose_name="نوع تسویه",
            ),
        ),
    ]
