from django.urls import path

from . import views

app_name = "instructors"

urlpatterns = [
    path("", views.instructor_list_view, name="list"),
    path("add/", views.instructor_add_view, name="add"),
    path("my-courses/", views.my_teaching_view, name="my_courses"),
    path("<int:pk>/", views.instructor_detail_view, name="detail"),
    path("<int:pk>/assign/", views.assign_offering_view, name="assign"),
    path("assignments/<int:assignment_pk>/remove/", views.remove_assignment_view, name="remove_assignment"),
]
