from django.urls import path

from . import views

app_name = "announcements"

urlpatterns = [
    path("", views.announcement_list_view, name="list"),
    path("create/", views.announcement_create_view, name="create"),
    path("<int:pk>/archive/", views.announcement_archive_view, name="archive"),
    path("notifications/", views.notification_list_view, name="notifications"),
    path("notifications/<int:pk>/read/", views.notification_mark_read_view, name="mark_read"),
    path("notifications/read-all/", views.notification_mark_all_read_view, name="mark_all_read"),
]
