from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("children/", include("children.urls")),
    path("activities/", include("activities.urls")),
    path("assignments/", include("assignments.urls")),
]