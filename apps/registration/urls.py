from django.urls import path

from . import views

app_name = "registration"

urlpatterns = [
    path("", views.registration_home_view, name="home"),
    path("my/", views.my_registration_view, name="my_courses"),
    path("enroll/<int:offering_id>/", views.enroll_view, name="enroll"),
    path("<int:reg_id>/drop/", views.drop_view, name="drop"),
    path("manage/", views.manage_registrations_view, name="manage"),
    path("manage/override/", views.override_enroll_view, name="override"),
    path("manage/<int:reg_id>/approve/", views.approve_view, name="approve"),
    path("manage/<int:reg_id>/reject/", views.reject_view, name="reject"),
]
