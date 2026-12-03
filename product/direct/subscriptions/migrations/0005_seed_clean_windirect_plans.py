"""مایگریشن داده‌ای برای پاک‌سازی امن پلن‌های قبلی و بارگذاری پلن‌های استاندارد وین دایرکت."""

from django.db import migrations


NEW_PLANS = [
    {
        "code": "trial-7d",
        "name": "دوره آزمایشی رایگان",
        "description": "تست کامل تمام امکانات وین دایرکت به مدت ۷ روز رایگان بدون نیاز به کارت بانکی",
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
        "offers": [
            (7, 0),
        ],
    },
    {
        "code": "basic",
        "name": "پلن پایه",
        "description": "مناسب پیج‌های تازه‌کار و فروشگاهی برای پاسخ خودکار به کامنت، استوری و دایرکت",
        "level": 1,
        "is_trial": False,
        "smart_comments": True,
        "smart_direct": True,
        "showcases": False,
        "forms": False,
        "max_pages": 1,
        "is_active": True,
        "is_featured": False,
        "position": 1,
        "offers": [
            (30, 390000),
            (90, 990000),
            (365, 3290000),
        ],
    },
    {
        "code": "pro",
        "name": "پلن حرفه‌ای",
        "description": "مناسب فروشگاه‌های فعال اینستاگرامی با پاسخ هوشمند یکپارچه و ویترین‌ساز اسلایدی",
        "level": 2,
        "is_trial": False,
        "smart_comments": True,
        "smart_direct": True,
        "showcases": True,
        "forms": False,
        "max_pages": 3,
        "is_active": True,
        "is_featured": True,
        "position": 2,
        "offers": [
            (30, 690000),
            (90, 1790000),
            (365, 5990000),
        ],
    },
    {
        "code": "business",
        "name": "پلن سازمانی",
        "description": "مناسب برندها، آژانس‌ها و تیم‌های فروش حرفه‌ای با فرم‌ساز هوشمند و اتصال تا ۱۰ پیج",
        "level": 3,
        "is_trial": False,
        "smart_comments": True,
        "smart_direct": True,
        "showcases": True,
        "forms": True,
        "max_pages": 10,
        "is_active": True,
        "is_featured": False,
        "position": 3,
        "offers": [
            (30, 1190000),
            (90, 3090000),
            (365, 9990000),
        ],
    },
]


def seed_clean_plans(apps, schema_editor):
    SubscriptionPlan = apps.get_model("subscriptions", "SubscriptionPlan")
    SubscriptionOffer = apps.get_model("subscriptions", "SubscriptionOffer")
    SubscriptionOrder = apps.get_model("subscriptions", "SubscriptionOrder")
    UserSubscription = apps.get_model("subscriptions", "UserSubscription")

    new_codes = {item["code"] for item in NEW_PLANS}

    # ۱) شناسایی آفرهایی که در سفارش‌ها یا اشتراک‌های قبلی ارجاع دارند (برای جلوگیری از ProtectedError)
    protected_offer_ids = set(
        SubscriptionOrder.objects.values_list("offer_id", flat=True)
    ) | set(
        UserSubscription.objects.values_list("offer_id", flat=True)
    )

    # ۲) حذف آفرهای بدون ارجاع و غیرفعال‌سازی آفرهای تاریخی
    SubscriptionOffer.objects.exclude(pk__in=protected_offer_ids).delete()
    SubscriptionOffer.objects.filter(pk__in=protected_offer_ids).update(is_active=False)

    # ۳) حذف پلن‌های بدون آفر و آرشیو ایمن پلن‌های تاریخی دارای سفارش
    protected_plan_ids = set(
        SubscriptionOffer.objects.filter(pk__in=protected_offer_ids).values_list("plan_id", flat=True)
    )
    SubscriptionPlan.objects.exclude(pk__in=protected_plan_ids).delete()
    for legacy_plan in SubscriptionPlan.objects.filter(pk__in=protected_plan_ids):
        legacy_plan.is_active = False
        legacy_plan.is_featured = False
        if legacy_plan.code in new_codes:
            legacy_plan.code = f"{legacy_plan.code}-legacy-{legacy_plan.pk}"
        legacy_plan.save(update_fields=["is_active", "is_featured", "code"])

    # ۴) بارگذاری پلن‌ها و تعرفه‌های تمیز و منطقی وین دایرکت
    for spec in NEW_PLANS:
        offers = spec["offers"]
        plan_fields = {k: v for k, v in spec.items() if k not in ("code", "offers")}
        plan, _ = SubscriptionPlan.objects.update_or_create(
            code=spec["code"],
            defaults=plan_fields,
        )
        for duration_days, price in offers:
            SubscriptionOffer.objects.update_or_create(
                plan=plan,
                duration_days=duration_days,
                defaults={"price": price, "is_active": True},
            )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("subscriptions", "0004_subscriptionorder_upgrade_renew"),
    ]

    operations = [
        migrations.RunPython(seed_clean_plans, noop_reverse),
    ]
