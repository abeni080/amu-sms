from django.urls import path

from . import views

app_name = "attendance"

urlpatterns = [
    path("", views.attendance_home_view, name="home"),
    path("my/", views.my_attendance_view, name="my_attendance"),
    path("offerings/<int:offering_id>/", views.offering_attendance_view, name="offering"),
    path("offerings/<int:offering_id>/sessions/create/", views.create_session_view, name="create_session"),
    path("sessions/<int:session_id>/mark/", views.mark_session_view, name="mark_session"),
]
