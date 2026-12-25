from django.urls import path

from . import views

app_name = "grading"

urlpatterns = [
    path("", views.grading_home_view, name="home"),
    path("my-results/", views.my_results_view, name="my_results"),
    path("scales/", views.grading_scales_view, name="scales"),
    path("history/", views.grade_history_view, name="history"),
    path("offerings/<int:offering_id>/", views.offering_gradebook_view, name="gradebook"),
    path("offerings/<int:offering_id>/assessments/add/", views.assessment_add_view, name="assessment_add"),
    path("offerings/<int:offering_id>/marks/save/", views.save_marks_view, name="save_marks"),
    path("offerings/<int:offering_id>/compute/", views.compute_grades_view, name="compute"),
    path("offerings/<int:offering_id>/submit/", views.submit_grades_view, name="submit"),
    path("offerings/<int:offering_id>/approve/", views.approve_grades_view, name="approve"),
    path("offerings/<int:offering_id>/publish/", views.publish_grades_view, name="publish"),
    path("grades/<int:grade_id>/revise/", views.revise_grade_view, name="revise_grade"),
]
