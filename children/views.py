from django.shortcuts import render

from django.contrib.messages.views import SuccessMessageMixin
from django.contrib.auth.mixins import UserPassesTestMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView, UpdateView

from . import services
from .forms import ChildForm, ClassroomForm


class AdminOrTeacherRequiredMixin(UserPassesTestMixin):
    """Admin or teacher only. Anonymous -> login redirect; parents -> 403.
    (A's mixins are single-role; this combines the two roles.)"""

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and getattr(user, "role", None) in (
            services.ADMIN,
            services.TEACHER,
        )


class UserFormKwargsMixin:
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs


# ---------- Classrooms ----------
class ClassroomListView(AdminOrTeacherRequiredMixin, ListView):
    template_name = "children/classroom_list.html"
    context_object_name = "classrooms"

    def get_queryset(self):
        return services.classrooms_for_user(self.request.user)


class ClassroomCreateView(AdminOrTeacherRequiredMixin, UserFormKwargsMixin, SuccessMessageMixin, CreateView):
    form_class = ClassroomForm
    template_name = "children/classroom_form.html"
    success_url = reverse_lazy("children:classroom_list")
    success_message = "Classroom created."

    def form_valid(self, form):
        services.assign_default_teacher(form.instance, self.request.user)
        return super().form_valid(form)


class ClassroomUpdateView(AdminOrTeacherRequiredMixin, UserFormKwargsMixin, SuccessMessageMixin, UpdateView):
    form_class = ClassroomForm
    template_name = "children/classroom_form.html"
    success_url = reverse_lazy("children:classroom_list")
    success_message = "Classroom updated."

    def get_queryset(self):
        return services.classrooms_for_user(self.request.user)


# ---------- Children ----------
class ChildListView(AdminOrTeacherRequiredMixin, ListView):
    template_name = "children/child_list.html"
    context_object_name = "children_list"

    def get_queryset(self):
        return services.children_for_user(self.request.user)


class ChildCreateView(AdminOrTeacherRequiredMixin, UserFormKwargsMixin, SuccessMessageMixin, CreateView):
    form_class = ChildForm
    template_name = "children/child_form.html"
    success_url = reverse_lazy("children:child_list")
    success_message = "Child added."


class ChildUpdateView(AdminOrTeacherRequiredMixin, UserFormKwargsMixin, SuccessMessageMixin, UpdateView):
    form_class = ChildForm
    template_name = "children/child_form.html"
    success_url = reverse_lazy("children:child_list")
    success_message = "Child updated."

    def get_queryset(self):
        return services.children_for_user(self.request.user)

# Create your views here.
