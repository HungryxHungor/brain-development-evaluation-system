from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from rest_framework.permissions import BasePermission

from .models import Role


class RoleRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Anonymous -> redirect to login; authenticated with wrong role/status -> 403."""

    required_role = None

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and user.is_approved and user.role == self.required_role


class AdminRequiredMixin(RoleRequiredMixin):
    required_role = Role.ADMIN


class TeacherRequiredMixin(RoleRequiredMixin):
    required_role = Role.TEACHER


class ParentRequiredMixin(RoleRequiredMixin):
    required_role = Role.PARENT


class _RolePermission(BasePermission):
    required_role = None

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_approved
            and user.role == self.required_role
        )


class IsAdminRole(_RolePermission):
    required_role = Role.ADMIN


class IsTeacherRole(_RolePermission):
    required_role = Role.TEACHER


class IsParentRole(_RolePermission):
    required_role = Role.PARENT