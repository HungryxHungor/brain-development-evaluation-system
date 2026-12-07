from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.ParentDashboardView.as_view(), name="dashboard"),
    path("children/<int:child_pk>/", views.ChildDailyReportView.as_view(), name="child_daily"),
]
