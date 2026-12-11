from django.urls import path
from support.views import api, detail, forward, hq, lines, list, windirect

app_name = "support"

urlpatterns = [
    # ==================== دفتر مرکزی (Global HQ — Support v2) ====================
    path("", hq.HQDashboardView.as_view(), name="dashboard"),
    path("finance/", hq.HQFinanceDashboardView.as_view(), name="finance_dashboard"),

    # ==================== لاین ۱: مانیتورینگ و مالی وین دایرکت ====================
    path("windirect/", windirect.WindirectSupportDashboardView.as_view(), name="windirect_dashboard"),
    path("windirect/finance/", windirect.WindirectFinanceDashboardView.as_view(), name="windirect_finance"),
    path("windirect/pages/", windirect.WindirectPagesListView.as_view(), name="windirect_pages"),
    path("windirect/executions/", windirect.WindirectExecutionsListView.as_view(), name="windirect_executions"),
    path("windirect/automations/", windirect.WindirectAutomationsListView.as_view(), name="windirect_automations"),
    path("windirect/subscriptions/", windirect.WindirectSubscriptionsListView.as_view(), name="windirect_subscriptions"),
    path("windirect/affiliates/", windirect.WindirectAffiliatesView.as_view(), name="windirect_affiliates"),
    path("windirect/pages/<int:pk>/", windirect.WindirectPageDetailView.as_view(), name="windirect_page_detail"),
    path("windirect/automations/<int:pk>/", windirect.WindirectAutomationDetailView.as_view(), name="windirect_automation_detail"),
    path("windirect/executions/<int:pk>/", windirect.WindirectExecutionDetailView.as_view(), name="windirect_execution_detail"),
    path("windirect/subscriptions/orders/<int:pk>/", windirect.WindirectOrderDetailView.as_view(), name="windirect_order_detail"),

    # ==================== لاین ۲: مانیتورینگ و مالی وین فوروارد ====================
    path("forward/", forward.ForwardSupportDashboardView.as_view(), name="forward_dashboard"),
    path("forward/finance/", forward.ForwardFinanceDashboardView.as_view(), name="forward_finance"),
    path("forward/jobs/", forward.ForwardJobListView.as_view(), name="forward_jobs"),
    path("forward/jobs/<int:pk>/", forward.ForwardJobDetailView.as_view(), name="forward_job_detail"),
    path("forward/channels/", forward.ForwardChannelListView.as_view(), name="forward_channels"),
    path("forward/channels/<int:pk>/", forward.ForwardChannelDetailView.as_view(), name="forward_channel_detail"),
    path("forward/hubs/", forward.ForwardHubsListView.as_view(), name="forward_hubs"),
    path("forward/tokens/", forward.ForwardTokenLedgerView.as_view(), name="forward_tokens"),
    path("forward/affiliates/", forward.ForwardAffiliatesView.as_view(), name="forward_affiliates"),
    path("forward/orders/<int:pk>/", forward.ForwardOrderDetailView.as_view(), name="forward_order_detail"),

    # ==================== لاین ۳: وین ادز (WinAds) ====================
    path("ads/", lines.AdsSupportDashboardView.as_view(), name="ads_dashboard"),
    path("ads/finance/", lines.AdsFinanceDashboardView.as_view(), name="ads_finance"),

    # ==================== لاین ۴: وین مدیا (WinMedia) ====================
    path("media/", lines.MediaSupportDashboardView.as_view(), name="media_dashboard"),
    path("media/finance/", lines.MediaFinanceDashboardView.as_view(), name="media_finance"),

    # ==================== لاین ۵: وین مارکت (WinMarket) ====================
    path("market/", lines.MarketSupportDashboardView.as_view(), name="market_dashboard"),
    path("market/finance/", lines.MarketFinanceDashboardView.as_view(), name="market_finance"),
    path("market/orders/", lines.MarketOrderListView.as_view(), name="market_orders"),
    path("market/orders/<int:pk>/", lines.MarketOrderDetailView.as_view(), name="market_order_detail"),
    path("market/products/", lines.MarketProductListView.as_view(), name="market_products"),

    # ==================== عملیات مشترک و لیست/جزئیات وین ادز و وین مدیا ====================
    path("content-orders/", list.ContentOrderListView.as_view(), name="content_order_list"),
    path("notifications/", list.NotificationListView.as_view(), name="notification_list"),
    path("bookings/", list.CampaignBookingListView.as_view(), name="booking_list"),
    path("campaigns/", list.CampaignListView.as_view(), name="campaign_list"),
    path("channels/", list.ChannelListView.as_view(), name="channel_list"),
    path("tickets/", list.TicketListView.as_view(), name="ticket_list"),
    path("reports/", list.ReportListView.as_view(), name="report_list"),
    path("users/", list.UserListView.as_view(), name="user_list"),
    path("teams/", list.TeamListView.as_view(), name="team_list"),

    path("content-orders/<int:pk>/", detail.ContentOrderDetailView.as_view(), name="content_order_detail"),
    path("campaigns/<int:pk>/", detail.CampaignDetailView.as_view(), name="campaign_detail"),
    path("channels/<int:pk>/", detail.ChannelDetailView.as_view(), name="channel_detail"),
    path("reports/<int:pk>/", detail.ReportDetailView.as_view(), name="report_detail"),
    path("tickets/<int:pk>/", detail.TicketDetailView.as_view(), name="ticket_detail"),
    path("users/<int:pk>/", detail.UserDetailView.as_view(), name="user_detail"),
    path("teams/<int:pk>/", detail.TeamDetailView.as_view(), name="team_detail"),

    # اکشن‌های عملیاتی تایید/رد وین ادز و پاسخ تیکت
    path("campaigns/<int:pk>/approve/", api.CampaignApproveView.as_view(), name="campaign_approve"),
    path("campaigns/<int:pk>/reject/", api.CampaignRejectView.as_view(), name="campaign_reject"),
    path("channels/<int:pk>/approve/", api.ChannelApproveView.as_view(), name="channel_approve"),
    path("channels/<int:pk>/reject/", api.ChannelRejectView.as_view(), name="channel_reject"),
    path("reports/<int:pk>/approve/", api.ReportApproveView.as_view(), name="report_approve"),
    path("reports/<int:pk>/reject/", api.ReportRejectView.as_view(), name="report_reject"),
    path("tickets/<int:pk>/reply/", api.TicketReplyView.as_view(), name="ticket_reply"),
]
