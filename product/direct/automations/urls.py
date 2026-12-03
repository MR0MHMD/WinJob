"""مسیرهای URL اپ پاسخ هوشمند (قوانین، گزارش اجراها و API آپلود/حذف رسانه)."""

from django.urls import path

from . import views

urlpatterns = [
    path("automations/", views.rules, name="rules"),
    path("automations/new/", views.rule_create, name="rule_create"),
    path("automations/<int:pk>/edit/", views.rule_edit, name="rule_edit"),
    path("automations/<int:pk>/toggle/", views.rule_toggle, name="rule_toggle"),
    path("automations/<int:pk>/delete/", views.rule_delete, name="rule_delete"),
    path("logs/", views.logs, name="logs"),
    path("api/media/upload/", views.upload_media, name="upload_media"),
    path("api/media/<int:pk>/delete/", views.delete_media, name="delete_media"),
]
