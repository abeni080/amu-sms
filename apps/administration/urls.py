from django.urls import path

from . import views

app_name = "administration"

urlpatterns = [
    path("settings/", views.settings_list_view, name="settings"),
    path("settings/<int:pk>/update/", views.setting_update_view, name="setting_update"),
    path("backups/", views.backups_view, name="backups"),
    path("backups/create/", views.backup_create_view, name="backup_create"),
]
