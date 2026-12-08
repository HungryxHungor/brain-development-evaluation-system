from django.contrib.auth.views import LogoutView
from django.urls import path
from django.contrib.auth import views as auth_views
from django.urls import reverse_lazy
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
    path("profile/", views.ProfileEditView.as_view(), name="profile"),
    path(
    "profile/password/",
    auth_views.PasswordChangeView.as_view(
        template_name="accounts/password_change.html",
        success_url=reverse_lazy("accounts:profile"),
    ),
    name="password_change",
),
]