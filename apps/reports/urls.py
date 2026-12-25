from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.reports_home_view, name="home"),
    path("students/", views.student_list_report_view, name="students"),
    path("departments/", views.department_report_view, name="departments"),
    path("registrations/", views.registration_report_view, name="registrations"),
    path("semester-results/", views.semester_results_report_view, name="semester_results"),
    path("attendance/<int:offering_id>/", views.attendance_report_view, name="attendance"),
    path("transcript/<int:student_id>/", views.transcript_view, name="transcript"),
]
