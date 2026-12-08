from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils.functional import cached_property
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import DetailView, FormView, ListView, TemplateView
from datetime import date

from accounts import services as account_services
from accounts.models import ApprovalStatus, Role, User
from accounts.permissions import AdminRequiredMixin
from accounts.services import UserActionError
from activities.models import Activity, ActivityCategory

from . import services
from .forms import CategoryForm, UserEditForm
from .services import ContentActionError
from .forms import DateRangeForm
from django.views.generic import TemplateView
from django.shortcuts import redirect
from django.http import HttpResponse


class DashboardHomeView(AdminRequiredMixin, TemplateView):
    template_name = "dashboard_admin/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["counts"] = services.get_dashboard_counts()
        return context


# ---------------------------------------------------------------- shared POST-only base

class AdminActionView(AdminRequiredMixin, View):
    """POST-only base for admin actions on one object. Rule errors become messages."""

    http_method_names = ["post"]
    model = None
    default_url_name = None

    def perform(self, request, target):
        raise NotImplementedError

    def post(self, request, pk):
        target = get_object_or_404(self.model, pk=pk)
        try:
            self.perform(request, target)
        except (UserActionError, ContentActionError) as exc:
            messages.error(request, str(exc))
        return redirect(self.get_success_url())

    def get_success_url(self):
        next_url = self.request.POST.get("next", "")
        if url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={self.request.get_host()},
            require_https=self.request.is_secure(),
        ):
            return next_url
        return reverse(self.default_url_name)


# ---------------------------------------------------------------- registrations + users

class ApprovalQueueView(AdminRequiredMixin, ListView):
    template_name = "dashboard_admin/approval_queue.html"
    context_object_name = "pending_users"

    def get_queryset(self):
        return services.get_pending_registrations(self.request.GET.get("role"))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["role_filter"] = services.clean_choice(
            self.request.GET.get("role"), services.QUEUE_ROLES
        )
        return context


class UserListView(AdminRequiredMixin, ListView):
    template_name = "dashboard_admin/user_list.html"
    context_object_name = "managed_users"

    def get_queryset(self):
        return services.filter_users(
            search=self.request.GET.get("q", ""),
            role=self.request.GET.get("role", ""),
            approval_status=self.request.GET.get("approval_status", ""),
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            search=self.request.GET.get("q", "").strip(),
            role_filter=services.clean_choice(self.request.GET.get("role"), Role.values),
            status_filter=services.clean_choice(
                self.request.GET.get("approval_status"), ApprovalStatus.values
            ),
            role_choices=Role.choices,
            status_choices=ApprovalStatus.choices,
        )
        return context


class UserActionView(AdminActionView):
    model = User
    default_url_name = "dashboard_admin:user_list"


class UserApproveView(UserActionView):
    def perform(self, request, target):
        account_services.approve_user(request.user, target)
        messages.success(request, f"{target} was approved.")
        reminder = account_services.get_approval_followup(target)
        if reminder:
            messages.info(request, reminder)


class UserRejectView(UserActionView):
    def perform(self, request, target):
        account_services.reject_user(request.user, target)
        messages.success(request, f"{target} was rejected.")


class UserDeactivateView(UserActionView):
    def perform(self, request, target):
        account_services.deactivate_user(request.user, target)
        messages.success(request, f"{target} was deactivated.")


class UserReactivateView(UserActionView):
    def perform(self, request, target):
        account_services.reactivate_user(request.user, target)
        messages.success(request, f"{target} was reactivated.")


class UserUpdateView(AdminRequiredMixin, FormView):
    template_name = "dashboard_admin/user_edit.html"
    form_class = UserEditForm
    success_url = reverse_lazy("dashboard_admin:user_list")

    @cached_property
    def target_user(self):
        return get_object_or_404(User, pk=self.kwargs["pk"])

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["target"] = self.target_user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["target_user"] = self.target_user
        context["is_protected"] = self.target_user.role == Role.ADMIN
        return context

    def form_valid(self, form):
        target = self.target_user
        previous_status = target.approval_status
        try:
            updated = account_services.update_user(
                self.request.user,
                target,
                full_name=form.cleaned_data["full_name"],
                role=form.cleaned_data.get("role"),
                approval_status=form.cleaned_data.get("approval_status"),
            )
        except UserActionError as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)

        messages.success(self.request, f"{updated} was updated.")
        if previous_status != ApprovalStatus.APPROVED and updated.approval_status == ApprovalStatus.APPROVED:
            reminder = account_services.get_approval_followup(updated)
            if reminder:
                messages.info(self.request, reminder)
        return super().form_valid(form)


# ---------------------------------------------------------------- categories

class CategoryListView(AdminRequiredMixin, ListView):
    template_name = "dashboard_admin/category_list.html"
    context_object_name = "categories"

    def get_queryset(self):
        return services.get_categories_with_counts()


class CategoryCreateView(AdminRequiredMixin, FormView):
    template_name = "dashboard_admin/category_form.html"
    form_class = CategoryForm
    success_url = reverse_lazy("dashboard_admin:category_list")
    extra_context = {"page_title": "New category", "submit_label": "Create category"}

    def form_valid(self, form):
        try:
            category = services.create_category(self.request.user, form.cleaned_data["name"])
        except ContentActionError as exc:
            form.add_error("name", str(exc))
            return self.form_invalid(form)
        messages.success(self.request, f'Category "{category.name}" was created.')
        return super().form_valid(form)


class CategoryRenameView(AdminRequiredMixin, FormView):
    template_name = "dashboard_admin/category_form.html"
    form_class = CategoryForm
    success_url = reverse_lazy("dashboard_admin:category_list")
    extra_context = {"page_title": "Rename category", "submit_label": "Save name"}

    @cached_property
    def category(self):
        return get_object_or_404(ActivityCategory, pk=self.kwargs["pk"])

    def get_initial(self):
        return {"name": self.category.name}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["category"] = self.category
        return context

    def form_valid(self, form):
        try:
            category = services.rename_category(
                self.request.user, self.category, form.cleaned_data["name"]
            )
        except ContentActionError as exc:
            form.add_error("name", str(exc))
            return self.form_invalid(form)
        messages.success(self.request, f'Category renamed to "{category.name}".')
        return super().form_valid(form)


class CategoryDeleteView(AdminActionView):
    model = ActivityCategory
    default_url_name = "dashboard_admin:category_list"

    def perform(self, request, target):
        name = target.name
        services.delete_category(request.user, target)
        messages.success(request, f'Category "{name}" was deleted.')


# ---------------------------------------------------------------- activity moderation

class ModerationQueueView(AdminRequiredMixin, ListView):
    template_name = "dashboard_admin/moderation_queue.html"
    context_object_name = "pending_activities"

    def get_queryset(self):
        return services.get_pending_activities()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["pending_count"] = services.count_pending_activities()
        return context


class AdminActivityListView(AdminRequiredMixin, ListView):
    template_name = "dashboard_admin/activity_list.html"
    context_object_name = "activities"

    def get_queryset(self):
        params = self.request.GET
        return services.filter_activities(
            search=params.get("q", ""),
            status=params.get("status", ""),
            category=params.get("category", ""),
            age_group=params.get("age_group", ""),
            source_type=params.get("source_type", ""),
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET
        context.update(
            search=params.get("q", "").strip(),
            status_filter=services.clean_choice(params.get("status"), Activity.Status.values),
            category_filter=services.clean_category_filter(params.get("category")),
            age_filter=services.clean_choice(params.get("age_group"), services.AGE_GROUP_VALUES),
            source_filter=services.clean_choice(
                params.get("source_type"), Activity.SourceType.values
            ),
            status_choices=Activity.Status.choices,
            category_choices=ActivityCategory.objects.order_by("name"),
            age_choices=services.AGE_GROUP_CHOICES,
            source_choices=Activity.SourceType.choices,
        )
        return context


class AdminActivityDetailView(AdminRequiredMixin, DetailView):
    template_name = "dashboard_admin/activity_detail.html"
    context_object_name = "activity"

    def get_queryset(self):
        return services.get_activity_queryset()


class ActivityActionView(AdminActionView):
    model = Activity
    default_url_name = "dashboard_admin:activity_list"


class ActivityApproveView(ActivityActionView):
    default_url_name = "dashboard_admin:moderation_queue"

    def perform(self, request, target):
        services.approve_activity(request.user, target)
        messages.success(request, f'"{target.title}" was approved.')


class ActivityRejectView(ActivityActionView):
    default_url_name = "dashboard_admin:moderation_queue"

    def perform(self, request, target):
        services.reject_activity(request.user, target)
        messages.success(request, f'"{target.title}" was rejected and returned to draft.')


class ActivityRemoveView(ActivityActionView):
    def perform(self, request, target):
        services.remove_activity(request.user, target)
        messages.success(request, f'"{target.title}" was removed.')


class ActivityRestoreView(ActivityActionView):
    def perform(self, request, target):
        services.restore_activity(request.user, target)
        messages.success(request, f'"{target.title}" was restored and approved.')


def _parse_range(params):
    form = DateRangeForm(params or None)
    if form.is_bound and form.is_valid():
        return form, form.cleaned_data["date_from"], form.cleaned_data["date_to"]
    return form, None, None


class StatisticsView(AdminRequiredMixin, TemplateView):
    template_name = "dashboard_admin/statistics.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form, date_from, date_to = _parse_range(self.request.GET)
        context.update(services.build_statistics(date_from, date_to))
        context["form"] = form
        context["export_query"] = self.request.GET.urlencode() if form.is_valid() else ""
        context["disclaimer"] = services.DISCLAIMER
        return context


class StatisticsExportView(AdminRequiredMixin, View):
    def get(self, request, *args, **kwargs):
        form, date_from, date_to = _parse_range(request.GET)
        if form.is_bound and not form.is_valid():
            return redirect("dashboard_admin:statistics")
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="platform_statistics_{date.today().isoformat()}.csv"'
        )
        response.write("\ufeff")  # BOM so Excel reads UTF-8 names correctly
        services.write_stats_csv(response, date_from, date_to)
        return response