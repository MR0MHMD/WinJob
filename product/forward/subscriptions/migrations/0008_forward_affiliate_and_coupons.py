# Generated manually for WinForward Affiliate, 5-Digit Referral & Coupon Infrastructure

from django.conf import settings
import django.core.validators
from django.db import migrations, models
import django.db.models.deletion
import django_jalali.db.models


class Migration(migrations.Migration):

    dependencies = [
        ("forward_subscriptions", "0007_alter_forwardplatformaccess_platform_slug_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ForwardCoupon",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=50, unique=True, verbose_name="کد تخفیف")),
                (
                    "discount_type",
                    models.CharField(
                        choices=[("percentage", "درصدی"), ("fixed", "مبلغ ثابت")],
                        max_length=20,
                        verbose_name="نوع تخفیف",
                    ),
                ),
                ("value", models.DecimalField(decimal_places=2, max_digits=10, verbose_name="مقدار")),
                ("max_uses", models.PositiveIntegerField(blank=True, null=True, verbose_name="حداکثر استفاده")),
                ("used_count", models.PositiveIntegerField(default=0, verbose_name="تعداد استفاده")),
                ("expires_at", django_jalali.db.models.jDateTimeField(blank=True, null=True, verbose_name="تاریخ انقضا")),
                ("is_active", models.BooleanField(default=True, verbose_name="فعال")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")),
                ("updated_at", django_jalali.db.models.jDateTimeField(auto_now=True, verbose_name="تاریخ ویرایش")),
            ],
            options={
                "verbose_name": "کد تخفیف وین فوروارد (آرشیو)",
                "verbose_name_plural": "کدهای تخفیف وین فوروارد (آرشیو)",
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="ForwardReferralCode",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "code",
                    models.CharField(
                        blank=True,
                        help_text="دقیقاً ۵ رقم عددی؛ در صورت خالی گذاشتن، به‌صورت خودکار ساخته می‌شود.",
                        max_length=5,
                        unique=True,
                        validators=[
                            django.core.validators.RegexValidator(
                                "^\\d{5}$",
                                "کد معرف باید دقیقاً یک عدد ۵ رقمی (مثلاً 48291) باشد.",
                            )
                        ],
                        verbose_name="کد معرف",
                    ),
                ),
                (
                    "role",
                    models.CharField(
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
                ("is_active", models.BooleanField(default=True, verbose_name="فعال")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")),
                (
                    "owner",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="winforward_referral_code",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="صاحب کد",
                    ),
                ),
                (
                    "parent_partner",
                    models.ForeignKey(
                        blank=True,
                        help_text="فقط برای بازاریاب‌های زیرمجموعه مقداردهی می‌شود.",
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="winforward_sub_marketers",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="شریک تجاری بالادستی",
                    ),
                ),
            ],
            options={
                "verbose_name": "کد معرف وین فوروارد",
                "verbose_name_plural": "کدهای معرف وین فوروارد",
                "ordering": ["-pk"],
            },
        ),
        migrations.AddField(
            model_name="forwardsubscriptionaccount",
            name="acquired_by_marketer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="winforward_marketer_accounts",
                to=settings.AUTH_USER_MODEL,
                verbose_name="بازاریاب زیرمجموعه جذب‌کننده",
            ),
        ),
        migrations.AddField(
            model_name="forwardsubscriptionaccount",
            name="acquired_by_partner",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="winforward_acquired_accounts",
                to=settings.AUTH_USER_MODEL,
                verbose_name="شریک تجاری جذب‌کننده (مادام‌العمر)",
            ),
        ),
        migrations.AddField(
            model_name="forwardsubscriptionaccount",
            name="acquired_via_referral",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="acquired_accounts",
                to="forward_subscriptions.forwardreferralcode",
                verbose_name="کد معرف جذب اولیه",
            ),
        ),
        migrations.AddField(
            model_name="forwardsubscriptionorder",
            name="buyer_gift_tokens",
            field=models.PositiveIntegerField(default=0, verbose_name="توکن هدیه خریدار (+۱۰٪)"),
        ),
        migrations.AddField(
            model_name="forwardsubscriptionorder",
            name="referral",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="orders",
                to="forward_subscriptions.forwardreferralcode",
                verbose_name="کد معرف",
            ),
        ),
        migrations.AddField(
            model_name="forwardsubscriptionorder",
            name="referrer_gift_tokens",
            field=models.PositiveIntegerField(default=0, verbose_name="توکن هدیه صاحب کد (+۵٪)"),
        ),
        migrations.AlterField(
            model_name="forwardtokentransaction",
            name="tx_type",
            field=models.CharField(
                choices=[
                    ("gift", "هدیه رایگان اولیه"),
                    ("purchase", "خرید بسته توکن"),
                    ("referral_bonus", "هدیه کد معرف"),
                    ("spend", "مصرف ارسال پیام"),
                    ("admin_adjust", "ویرایش دستی ادمین"),
                    ("refund", "بازگشت توکن"),
                ],
                db_index=True,
                max_length=20,
                verbose_name="نوع تراکنش",
            ),
        ),
        migrations.CreateModel(
            name="ForwardReferralRedemption",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("buyer_tokens", models.PositiveIntegerField(default=0, verbose_name="توکن هدیه خریدار (+۱۰٪)")),
                ("owner_tokens", models.PositiveIntegerField(default=0, verbose_name="توکن هدیه صاحب کد (+۵٪)")),
                ("created_at", django_jalali.db.models.jDateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")),
                (
                    "buyer",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="winforward_referral_redemptions",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="خریدار",
                    ),
                ),
                (
                    "order",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="referral_redemption",
                        to="forward_subscriptions.forwardsubscriptionorder",
                        verbose_name="سفارش موفق",
                    ),
                ),
                (
                    "referral",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="redemptions",
                        to="forward_subscriptions.forwardreferralcode",
                        verbose_name="کد معرف",
                    ),
                ),
            ],
            options={
                "verbose_name": "استفاده موفق از کد معرف وین فوروارد",
                "verbose_name_plural": "استفاده‌های موفق از کد معرف وین فوروارد",
                "ordering": ["-pk"],
            },
        ),
        migrations.AddConstraint(
            model_name="forwardreferralredemption",
            constraint=models.UniqueConstraint(fields=("buyer", "referral"), name="wf_buyer_referral_once"),
        ),
        migrations.CreateModel(
            name="ForwardAffiliateCommission",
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
                            ("lifetime_renewal", "خرید بعدی مادام‌العمر مشتری جذب‌شده"),
                        ],
                        default="organic",
                        max_length=30,
                        verbose_name="سناریوی تسهیم",
                    ),
                ),
                ("net_amount", models.PositiveBigIntegerField(default=0, verbose_name="مبلغ خالص بدون مالیات (تومان)")),
                ("server_maintenance", models.PositiveBigIntegerField(default=0, verbose_name="نگهداری سیستم ۱۰٪ (تومان)")),
                ("net_profit", models.PositiveBigIntegerField(default=0, verbose_name="سود خالص قابل تقسیم ۹۰٪ (تومان)")),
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
                        related_name="winforward_marketer_commissions",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="بازاریاب زیرمجموعه",
                    ),
                ),
                (
                    "order",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="affiliate_commission",
                        to="forward_subscriptions.forwardsubscriptionorder",
                        verbose_name="سفارش توکن",
                    ),
                ),
                (
                    "partner_user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="winforward_partner_commissions",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="شریک تجاری",
                    ),
                ),
            ],
            options={
                "verbose_name": "تسهیم درآمد وین فوروارد",
                "verbose_name_plural": "تسهیم‌های درآمد وین فوروارد",
                "ordering": ["-pk"],
            },
        ),
        migrations.AddIndex(
            model_name="forwardaffiliatecommission",
            index=models.Index(fields=["partner_user", "created_at"], name="wf_aff_partner_dt"),
        ),
        migrations.AddIndex(
            model_name="forwardaffiliatecommission",
            index=models.Index(fields=["marketer_user", "created_at"], name="wf_aff_marketer_dt"),
        ),
    ]
