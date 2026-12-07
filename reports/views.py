from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.generic import ListView, TemplateView

from accounts.permissions import ParentRequiredMixin
from assignments.models import DailyAssignment
from children.models import Child

from .forms import ReportDateForm


class ParentDashboardView(ParentRequiredMixin, ListView):
    template_name = "reports/parent_dashboard.html"
    context_object_name = "children"

    def get_queryset(self):
        return Child.objects.filter(parent=self.request.user).select_related("classroom").order_by(
            "full_name"
        )


class ChildDailyReportView(ParentRequiredMixin, TemplateView):
    template_name = "reports/child_daily_report.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        child = get_object_or_404(
            Child.objects.select_related("classroom"),
            pk=self.kwargs["child_pk"],
            parent=self.request.user,
        )

        if "date" in self.request.GET:
            date_form = ReportDateForm(self.request.GET)
            selected_date = date_form.cleaned_data["date"] if date_form.is_valid() else None
        else:
            selected_date = timezone.localdate()
            date_form = ReportDateForm(initial={"date": selected_date})

        assignments = DailyAssignment.objects.none()
        if selected_date is not None:
            assignments = (
                DailyAssignment.objects.filter(child=child, date=selected_date)
                .select_related("activity", "activity__category", "evaluation")
                .order_by("activity__title")
            )

        context.update(
            {
                "child": child,
                "date_form": date_form,
                "selected_date": selected_date,
                "assignments": assignments,
            }
        )
        return context
