"""مسیرهای URL یکپارچه اپ ابزارهای تعاملی وین دایرکت (ویترین‌ساز و فرم‌ساز)."""

from django.urls import path, register_converter

from . import forms_views, showcases_views


class ShowcasesToolConverter:
    regex = "showcases"

    def to_python(self, value):
        return value

    def to_url(self, value):
        if value != "showcases":
            raise ValueError(value)
        return value


class FormsToolConverter:
    regex = "forms"

    def to_python(self, value):
        return value

    def to_url(self, value):
        if value != "forms":
            raise ValueError(value)
        return value


register_converter(ShowcasesToolConverter, "showcasestool")
register_converter(FormsToolConverter, "formstool")

urlpatterns = [
    # فرم‌ساز — پاسخ‌نامه‌ها و خروجی اکسل
    path("forms/<int:pk>/responses/", forms_views.submissions, name="submissions"),
    path("forms/<int:pk>/responses/export/", forms_views.export_submissions, name="export_submissions"),
    path(
        "forms/<int:pk>/responses/bulk-delete/",
        forms_views.submissions_bulk_delete,
        name="submissions_bulk_delete",
    ),
    path("forms/responses/<int:pk>/", forms_views.submission_detail, name="submission_detail"),
    path("forms/responses/<int:pk>/delete/", forms_views.submission_delete, name="submission_delete"),
    # فرم‌ساز — CRUD (/windirect/forms/...)
    path("<formstool:kind>/", forms_views.asset_list, name="asset_list"),
    path("<formstool:kind>/new/", forms_views.asset_edit, name="asset_create"),
    path("<formstool:kind>/<int:pk>/edit/", forms_views.asset_edit, name="asset_edit"),
    path("<formstool:kind>/<int:pk>/toggle/", forms_views.asset_toggle, name="asset_toggle"),
    path("<formstool:kind>/<int:pk>/delete/", forms_views.asset_delete, name="asset_delete"),
    # ویترین‌ساز — CRUD (/windirect/showcases/...)
    path("<showcasestool:kind>/", showcases_views.asset_list, name="asset_list"),
    path("<showcasestool:kind>/new/", showcases_views.asset_edit, name="asset_create"),
    path("<showcasestool:kind>/<int:pk>/edit/", showcases_views.asset_edit, name="asset_edit"),
    path("<showcasestool:kind>/<int:pk>/toggle/", showcases_views.asset_toggle, name="asset_toggle"),
    path("<showcasestool:kind>/<int:pk>/delete/", showcases_views.asset_delete, name="asset_delete"),
]
