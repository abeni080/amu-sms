from django.urls import path

from . import views

app_name = "students"

urlpatterns = [
    path("", views.student_list_view, name="list"),
    path("register/", views.student_register_view, name="register"),
    path("ajax/programs/", views.ajax_programs_by_department, name="ajax_programs"),
    path("<int:student_id>/", views.student_detail_view, name="detail"),
    path("<int:student_id>/edit/", views.student_edit_view, name="edit"),
    path("<int:student_id>/status/", views.student_status_change_view, name="status_change"),
    path("<int:student_id>/archive/", views.student_archive_view, name="archive"),
    path("<int:student_id>/restore/", views.student_restore_view, name="restore"),
    path("<int:student_id>/photo/", views.student_photo_view, name="photo"),
]
