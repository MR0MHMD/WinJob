from django.urls import path
from .views import api_views, auth_views, views, auth_api_views

app_name = 'accounts'

urlpatterns = [
    # auth_views
    path('login/', auth_views.login_view, name='login'),
    path('logout/', auth_views.logout_view, name='logout'),
    path('register/', auth_views.register_view, name='register'),
    path('verify-otp/', auth_views.verify_otp_view, name='verify_otp'),

    # view
    path('profile/edit/', views.edit_profile, name='edit_profile'),

    # api_views
    path('delete_account/', api_views.delete_account, name='delete_account'),
    path('dashboard/router/', api_views.dashboard_router, name='dashboard_router'),
    path('activate-service/', api_views.activate_service_role, name='activate_service_role'),

    # auth_api_views
    path('api/request-otp/', auth_api_views.request_otp_api, name='request_otp_api'),
    path('api/check-phone/', auth_api_views.check_phone_api, name='check_phone_api'),
    path('api/verify-otp/', auth_api_views.verify_otp_api, name='verify_otp_api'),
    path('api/resend-otp/', auth_api_views.resend_otp_api, name='resend_otp_api'),
    path('api/set-new-password/', auth_api_views.set_new_password_api, name='set_new_password_api'),

    path('forgot-password/', auth_views.forgot_password_view, name='forgot_password'),
    path('reset-password/', auth_views.reset_password_view, name='reset_password'),
]
