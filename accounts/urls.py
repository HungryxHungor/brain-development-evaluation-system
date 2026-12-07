from django.contrib.auth.views import LogoutView
from django.urls import path

from reports.views import ParentDashboardView

from . import views

app_name = "accounts"

urlpatterns = [
    path("", views.HomeRedirectView.as_view(), name="home"),
    path("login/", views.AccountLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),  # POST only (Django 5)
    path("register/", views.RegisterView.as_view(), name="register"),
    path("pending/", views.PendingApprovalView.as_view(), name="pending"),
    path("dashboard/teacher/", views.TeacherDashboardView.as_view(), name="teacher_dashboard"),
    path("dashboard/parent/", ParentDashboardView.as_view(), name="parent_dashboard"),
]