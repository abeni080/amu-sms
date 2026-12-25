"""Root URL configuration for the AMU Student Management System."""
from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.generic.base import RedirectView

urlpatterns = [
    path(
        "favicon.ico",
        RedirectView.as_view(url=f"{settings.STATIC_URL}img/favicon.ico", permanent=True),
    ),
    path("django-admin/", admin.site.urls),
    path("auth/", include("apps.accounts.urls")),
    path("students/", include("apps.students.urls")),
    path("academics/", include("apps.academics.urls")),
    path("registration/", include("apps.registration.urls")),
    path("instructors/", include("apps.instructors.urls")),
    path("grading/", include("apps.grading.urls")),
    path("attendance/", include("apps.attendance.urls")),
    path("reports/", include("apps.reports.urls")),
    path("announcements/", include("apps.announcements.urls")),
    path("admin-settings/", include("apps.administration.urls")),
    path("", include("apps.core.urls")),
]

# Custom error handlers
handler403 = "apps.core.views.error_403"
handler404 = "apps.core.views.error_404"
handler500 = "apps.core.views.error_500"

if settings.DEBUG:
    urlpatterns = urlpatterns
