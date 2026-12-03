from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django_jalali.db.models


def ensure_bundle_plan_and_offers(apps, schema_editor):
    """اطمینان از وجود پلن پایه سبد پویا (برای ارجاع FK سفارش‌ها) و پلن آزمایشی ۷ روزه."""
    SubscriptionPlan = apps.get_model("subscriptions", "SubscriptionPlan")
    SubscriptionOffer = apps.get_model("subscriptions", "SubscriptionOffer")

    # پلن آزمایشی ۷ روزه
    trial_plan, _ = SubscriptionPlan.objects.update_or_create(
        code="trial-7d",
        defaults={
            "name": "دوره آزمایشی رایگان",
            "description": "۷ روز تست کامل تمام امکانات وین دایرکت بدون نیاز به کارت بانکی",
            "level": 1,
            "is_trial": True,
            "smart_comments": True,
            "smart_direct": True,
            "showcases": True,
            "forms": True,
            "max_pages": 1,
            "is_active": True,
            "is_featured": False,
            "position": 0,
        },
    )
    SubscriptionOffer.objects.update_or_create(
        plan=trial_plan,
        duration_days=7,
        defaults={"price": 0, "is_active": True},
    )

    # پلن مرجع سبد پویا (اقتصادی + حرفه‌ای بر اساس تعداد پیج و فالوور)
    bundle_plan, _ = SubscriptionPlan.objects.update_or_create(
        code="windirect-bundle",
        defaults={
            "name": "اشتراک پویا وین دایرکت",
            "description": "انتخاب آزاد تعداد پیج‌های اقتصادی (تا ۳۰ هزار فالوور) و حرفه‌ای (بالای ۳۰ هزار فالوور) با دسترسی کامل به تمام امکانات",
            "level": 1,
            "is_trial": False,
            "smart_comments": True,
            "smart_direct": True,
            "showcases": True,
            "forms": True,
            "max_pages": 1,
            "is_active": True,
            "is_featured": True,
            "position": 1,
        },
    )
    for days, base_price in ((30, 499000), (90, 1392210), (365, 5389200)):
        SubscriptionOffer.objects.update_or_create(
            plan=bundle_plan,
            duration_days=days,
            defaults={"price": base_price, "is_active": True},
        )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("subscriptions", "0005_seed_clean_windirect_plans"),
    ]

    operations = [
        migrations.AddField(
            model_name="referralcode",
            name="role",
            field=models.CharField(
                choices=[
                    ("customer", "مشتری"),
                    ("partner", "شریک تجاری (بازاریاب اصلی)"),
                    ("marketer", "بازاریاب زیرمجموعه"),
                ],
                default="customer",
                max_length=15,
                verbose_name="نقش کد معرف",
            ),
        ),
        migrations.AddField(
            model_name="referralcode",
            name="parent_partner",
            field=models.ForeignKey(
                blank=True,
                help_text="فقط برای بازاریاب‌های زیرمجموعه مقداردهی می‌شود.",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="windirect_sub_marketers",
                to=settings.AUTH_USER_MODEL,
                verbose_name="شریک تجاری بالادستی",
            ),
        ),
        migrations.AddField(
            model_name="subscriptionaccount",
            name="acquired_by_partner",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="windirect_acquired_accounts",
                to=settings.AUTH_USER_MODEL,
                verbose_name="شریک تجاری جذب‌کننده (مادام‌العمر)",
            ),
        ),
        migrations.AddField(
            model_name="subscriptionaccount",
            name="acquired_by_marketer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="windirect_marketer_accounts",
                to=settings.AUTH_USER_MODEL,
                verbose_name="بازاریاب زیرمجموعه جذب‌کننده",
            ),
        ),
        migrations.AddField(
            model_name="subscriptionaccount",
            name="acquired_via_referral",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="acquired_accounts",
                to="subscriptions.referralcode",
                verbose_name="کد معرف جذب اولیه",
            ),
        ),
        migrations.AddField(
            model_name="subscriptionaccount",
            name="pending_mismatch_penalty",
            field=models.PositiveIntegerField(
                default=0,
                help_text="در صورت اتصال پیج بالای ۳۰ هزار فالوور بدون ظرفیت حرفه‌ای، ۲۰٬۰۰۰ تومان ثبت و در ارتقای بعدی دریافت می‌شود.",
                verbose_name="جریمه معلق عدم تطابق فالوور (تومان)",
            ),
        ),
        migrations.AlterField(
            model_name="referralredemption",
            name="buyer",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="windirect_referral_redemptions",
                to=settings.AUTH_USER_MODEL,
                verbose_name="خریدار",
            ),
        ),
        migrations.AlterField(
            model_name="referralredemption",
            name="buyer_days",
            field=models.PositiveSmallIntegerField(default=3, verbose_name="روز هدیهٔ خریدار"),
        ),
        migrations.AlterField(
            model_name="referralredemption",
            name="owner_days",
            field=models.PositiveSmallIntegerField(default=0, verbose_name="روز هدیهٔ معرف"),
        ),
        migrations.AddConstraint(
            model_name="referralredemption",
            constraint=models.UniqueConstraint(
                fields=("buyer", "referral"),
                name="wd_buyer_referral_once",
            ),
        ),
        migrations.CreateModel(
            name="AffiliateCommission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("invoice_id", models.PositiveBigIntegerField(blank=True, null=True, verbose_name="شناسه فاکتور")),
                (
                    "scenario",
                    models.CharField(
                        choices=[
                            ("organic", "خرید مستقیم (بدون کد معرف)"),
                            ("customer_organic", "کد معرف مشتری مستقیم"),
                            ("partner_direct", "کد معرف شریک تجاری"),
                            ("marketer_sub", "کد معرف بازاریاب زیرمجموعه"),
                            ("customer_from_network", "کد معرف مشتری جذب‌شده (نسل ۱)"),
                            ("lifetime_renewal", "تمدید مادام‌العمر مشتری جذب‌شده"),
                        ],
                        default="organic",
                        max_length=30,
                        verbose_name="سناریوی تسهیم",
                    ),
                ),
                ("net_amount", models.PositiveBigIntegerField(default=0, verbose_name="مبلغ خالص بدون مالیات (تومان)")),
                ("api_cost", models.PositiveBigIntegerField(default=0, verbose_name="هزینه برآوردی API (تومان)")),
                ("server_maintenance", models.PositiveBigIntegerField(default=0, verbose_name="نگهداری سرور ۵٪ (تومان)")),
                ("net_profit", models.PositiveBigIntegerField(default=0, verbose_name="سود خالص قابل تقسیم (تومان)")),
                ("ceo_amount", models.PositiveBigIntegerField(default=0, verbose_name="سهم مدیرعامل")),
                ("developer_amount", models.PositiveBigIntegerField(default=0, verbose_name="سهم توسعه‌دهنده")),
                ("partner_amount", models.PositiveBigIntegerField(default=0, verbose_name="سهم شریک تجاری")),
                ("marketer_amount", models.PositiveBigIntegerField(default=0, verbose_name="سهم بازاریاب زیرمجموعه")),
                ("paid_out", models.BooleanField(default=False, verbose_name="واریز به کیف پول انجام شده")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")),
                (
                    "marketer_user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="windirect_marketer_commissions",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="بازاریاب زیرمجموعه",
                    ),
                ),
                (
                    "order",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="affiliate_commission",
                        to="subscriptions.subscriptionorder",
                        verbose_name="سفارش اشتراک",
                    ),
                ),
                (
                    "partner_user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="windirect_partner_commissions",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="شریک تجاری",
                    ),
                ),
            ],
            options={
                "verbose_name": "تسهیم درآمد وین دایرکت",
                "verbose_name_plural": "تسهیم‌های درآمد وین دایرکت",
                "db_table": "windirect_affiliatecommission",
                "ordering": ["-pk"],
            },
        ),
        migrations.AddIndex(
            model_name="affiliatecommission",
            index=models.Index(fields=["partner_user", "created_at"], name="wd_aff_partner_dt"),
        ),
        migrations.AddIndex(
            model_name="affiliatecommission",
            index=models.Index(fields=["marketer_user", "created_at"], name="wd_aff_marketer_dt"),
        ),
        migrations.RunPython(ensure_bundle_plan_and_offers, noop_reverse),
    ]
