"""مسیرهای URL اپ اشتراک‌ها، سبد پویا، کد معرف و پنل بازاریابی وین دایرکت."""

from django.urls import path

from . import views

urlpatterns = [
    path("plans/", views.plans, name="plans"),
    path("plans/bundle/checkout/", views.bundle_checkout, name="bundle_checkout"),
    path("plans/<int:pk>/trial/", views.trial, name="trial_activate"),
    path("plans/<int:offer_pk>/checkout/", views.checkout, name="checkout_offer"),
    path("subscription/", views.subscription, name="subscription"),
    path("subscription/orders/<int:pk>/", views.order_detail, name="subscription_order"),
    path("subscription/orders/<int:order_pk>/checkout/", views.checkout, name="subscription_checkout"),
    path("subscription/orders/<int:pk>/cancel/", views.cancel_order, name="subscription_cancel"),
    path(
        "subscription/orders/<int:pk>/referral/apply/",
        views.apply_referral,
        name="apply_subscription_referral",
    ),
    path(
        "subscription/orders/<int:pk>/referral/remove/",
        views.remove_referral,
        name="remove_subscription_referral",
    ),
    # پنل اختصاصی شریک تجاری و بازاریاب‌های زیرمجموعه
    path("affiliate/", views.affiliate_dashboard, name="affiliate_dashboard"),
    path("affiliate/api/chart/", views.affiliate_chart_api, name="affiliate_chart_api"),
    path("affiliate/set-code/", views.affiliate_set_code, name="affiliate_set_code"),
    path("affiliate/marketers/add/", views.affiliate_add_marketer, name="affiliate_add_marketer"),
    path(
        "affiliate/marketers/<int:pk>/toggle/",
        views.affiliate_toggle_marketer,
        name="affiliate_toggle_marketer",
    ),
]