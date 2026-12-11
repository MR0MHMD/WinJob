from django.urls import path
from . import views

app_name = "blog"

urlpatterns = [
    # صفحات عمومی بلاگ (سازگار با لینک‌های سایت‌مپ، صفحه اصلی و وین‌دایرکت)
    path("list/", views.post_list, name="list"),
    path("detail/<int:id>/<slug:slug>", views.post_detail, name="detail"),
    path("comment/<int:id>/<slug:slug>/<int:parent_id>", views.post_comment, name="comment"),

    # استودیوی اختصاصی انتشار و مدیریت بلاگ (فقط سوپریوزرها)
    path("studio/", views.studio_list, name="studio_list"),
    path("studio/new/", views.studio_editor, name="studio_create"),
    path("studio/<int:id>/edit/", views.studio_editor, name="studio_edit"),
    path("studio/<int:id>/toggle-status/", views.studio_toggle_status, name="studio_toggle_status"),
    path("studio/<int:id>/delete/", views.studio_delete, name="studio_delete"),
    path("studio/<int:id>/media/upload/", views.studio_media_upload, name="studio_media_upload"),
    path("studio/media/<int:media_id>/delete/", views.studio_media_delete, name="studio_media_delete"),
    path("studio/preview/", views.studio_preview, name="studio_preview"),
]
