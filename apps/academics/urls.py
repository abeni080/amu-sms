from django.urls import path

from . import views

app_name = "academics"

urlpatterns = [
    path("", views.overview_view, name="overview"),
    # Colleges
    path("colleges/", views.college_list_view, name="college_list"),
    path("colleges/add/", views.college_form_view, name="college_add"),
    path("colleges/<int:pk>/edit/", views.college_form_view, name="college_edit"),
    # Departments
    path("departments/", views.department_list_view, name="department_list"),
    path("departments/add/", views.department_form_view, name="department_add"),
    path("departments/<int:pk>/edit/", views.department_form_view, name="department_edit"),
    # Programs
    path("programs/", views.program_list_view, name="program_list"),
    path("programs/add/", views.program_form_view, name="program_add"),
    path("programs/<int:pk>/edit/", views.program_form_view, name="program_edit"),
    # Calendar (Years & Semesters)
    path("calendar/", views.calendar_view, name="calendar"),
    path("years/add/", views.year_form_view, name="year_add"),
    path("years/<int:pk>/edit/", views.year_form_view, name="year_edit"),
    path("semesters/add/", views.semester_form_view, name="semester_add"),
    path("semesters/<int:pk>/edit/", views.semester_form_view, name="semester_edit"),
    path("semesters/<int:pk>/activate/", views.semester_activate_view, name="semester_activate"),
    # Courses & Prerequisites
    path("courses/", views.course_list_view, name="course_list"),
    path("courses/add/", views.course_form_view, name="course_add"),
    path("courses/<int:pk>/", views.course_detail_view, name="course_detail"),
    path("courses/<int:pk>/edit/", views.course_form_view, name="course_edit"),
    path("courses/<int:course_pk>/prerequisites/add/", views.prerequisite_add_view, name="prerequisite_add"),
    path("prerequisites/<int:link_pk>/remove/", views.prerequisite_remove_view, name="prerequisite_remove"),
    path("courses/<int:course_pk>/curriculum/add/", views.program_course_add_view, name="program_course_add"),
    # Offerings
    path("offerings/", views.offering_list_view, name="offering_list"),
    path("offerings/add/", views.offering_form_view, name="offering_add"),
    path("offerings/<int:pk>/edit/", views.offering_form_view, name="offering_edit"),
]
