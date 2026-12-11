"""مسیرهای URL اپ اشتراک و بازاریابی وین فوروارد."""

from django.urls import path

from . import views

app_name = "forward_subscriptions"

urlpatterns = [
    path("", views.plans_view, name="plans"),
    path("order/create/", views.create_order_view, name="create_order"),
    path("order/<int:order_id>/", views.order_detail_view, name="order_detail"),
    path("order/<int:order_id>/referral/apply/", views.apply_referral_view, name="apply_referral"),
    path("order/<int:order_id>/referral/remove/", views.remove_referral_view, name="remove_referral"),
    path("order/<int:order_id>/pay-wallet/", views.pay_wallet_view, name="pay_wallet"),
    path("order/<int:order_id>/pay-gateway/", views.pay_gateway_view, name="pay_gateway"),
    path("order/<int:order_id>/cancel/", views.cancel_order_view, name="cancel_order"),

    # پنل بازاریابی و شریک تجاری وین فوروارد
    path("affiliate/", views.affiliate_dashboard_view, name="affiliate_dashboard"),
    path("affiliate/chart-data/", views.affiliate_chart_api, name="affiliate_chart_api"),
    path("affiliate/marketers/add/", views.affiliate_add_marketer_view, name="affiliate_add_marketer"),
    path("affiliate/marketers/<int:pk>/toggle/", views.affiliate_toggle_marketer_view, name="affiliate_toggle_marketer"),
]
