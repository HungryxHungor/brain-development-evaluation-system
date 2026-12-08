from django.shortcuts import render
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, UpdateView
from django.contrib import messages
from django.http import HttpResponseRedirect
from accounts.permissions import AdminRequiredMixin, TeacherRequiredMixin

from . import services
from .forms import ActivityFilterForm, ActivityForm, TeacherActivityForm
from .models import Activity


from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseRedirect



class AdminOrTeacherRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.role in ("ADMIN", "TEACHER")


class ActivityFilterMixin:
    paginate_by = 9

    def get_filter_form(self):
        if not hasattr(self, "_filter_form"):
            self._filter_form = ActivityFilterForm(self.request.GET or None)
        return self._filter_form

    def apply_filters(self, qs):
        form = self.get_filter_form()
        if form.is_bound and form.is_valid():
            cd = form.cleaned_data
            return services.filter_activities(
                qs, q=cd["q"], category=cd["category"], age_group=cd["age_group"]
            )
        return services.filter_activities(qs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        ctx["filter_form"] = self.get_filter_form()
        ctx["querystring"] = params.urlencode()
        return ctx


class ActivityLibraryView(TeacherRequiredMixin, ActivityFilterMixin, ListView):
    template_name = "activities/library.html"
    context_object_name = "activities"

    def get_queryset(self):
        return self.apply_filters(services.activities_visible_to(self.request.user))


class ActivityDetailView(AdminOrTeacherRequiredMixin, DetailView):
    template_name = "activities/detail.html"
    context_object_name = "activity"

    def get_queryset(self):
        return services.activities_visible_to(self.request.user)


class AdminActivityListView(AdminRequiredMixin, ActivityFilterMixin, ListView):
    template_name = "activities/admin_list.html"
    context_object_name = "activities"

    def get_queryset(self):
        return self.apply_filters(services.activities_visible_to(self.request.user))


class AdminActivityCreateView(AdminRequiredMixin, CreateView):
    model = Activity
    form_class = ActivityForm
    template_name = "activities/activity_form.html"
    success_url = reverse_lazy("activities:admin_list")

    def form_valid(self, form):
        self.object = services.save_library_activity(form.instance, self.request.user)
        messages.success(self.request, "Activity created.")
        return HttpResponseRedirect(self.get_success_url())

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["page_title"] = "New library activity"
        return ctx


class AdminActivityUpdateView(AdminRequiredMixin, SuccessMessageMixin, UpdateView):
    form_class = ActivityForm
    template_name = "activities/activity_form.html"
    success_url = reverse_lazy("activities:admin_list")
    success_message = "Activity updated."

    def get_queryset(self):
        return services.admin_editable_activities()

    def form_valid(self, form):
            self.object = services.save_library_activity(form.instance, self.request.user)
            messages.success(self.request, "Activity updated.")
            return HttpResponseRedirect(self.get_success_url())

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["page_title"] = "Edit library activity"
        return ctx
# Create your views here.


class MyActivityListView(TeacherRequiredMixin, ListView):
    template_name = "activities/my_list.html"
    context_object_name = "activities"
    paginate_by = 20

    def get_queryset(self):
        return services.get_my_activities(self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        for activity in context["activities"]:
            activity.can_edit = services.can_teacher_edit(activity, self.request.user)
        return context


class MyActivityCreateView(TeacherRequiredMixin, CreateView):
    form_class = TeacherActivityForm
    template_name = "activities/my_form.html"
    success_url = reverse_lazy("activities:my_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Create my activity"
        return context

    def form_valid(self, form):
        self.object = services.create_teacher_activity(
            teacher=self.request.user, data=form.cleaned_data
        )
        messages.success(self.request, "Activity submitted. Status: Pending approval.")
        return HttpResponseRedirect(self.get_success_url())


class MyActivityUpdateView(TeacherRequiredMixin, UpdateView):
    form_class = TeacherActivityForm
    template_name = "activities/my_form.html"
    success_url = reverse_lazy("activities:my_list")

    def get_queryset(self):
        # Ownership: other teachers' activities -> 404
        return services.get_my_activities(self.request.user)

    def get_object(self, queryset=None):
        activity = super().get_object(queryset)
        if not services.can_teacher_edit(activity, self.request.user):
            raise PermissionDenied
        return activity

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "Edit my activity"
        return context

    def form_valid(self, form):
        self.object = services.update_teacher_activity(
            activity=self.object, teacher=self.request.user, data=form.cleaned_data
        )
        messages.success(self.request, "Activity updated.")
        return HttpResponseRedirect(self.get_success_url())
