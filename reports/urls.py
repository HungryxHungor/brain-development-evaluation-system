from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.ParentDashboardView.as_view(), name="dashboard"),
    path("children/<int:child_pk>/", views.ChildDailyReportView.as_view(), name="child_daily"),
    path(
        "children/<int:child_pk>/progress/",
        views.ChildProgressReportView.as_view(),
        name="child_progress",
    ),
    path(
        "children/<int:child_pk>/progress/pdf/",
        views.ChildProgressReportPDFView.as_view(),
        name="child_progress_pdf",
    ),
]
