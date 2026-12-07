from datetime import timedelta

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from django.views.generic import ListView, TemplateView

from accounts.models import Role
from accounts.permissions import ParentRequiredMixin
from assignments.models import DailyAssignment
from children.models import Child

from .forms import ReportDateForm, ReportDateRangeForm
from .services import build_progress_report_pdf, get_child_progress


def get_progress_report_data(child, query_params):
    today = timezone.localdate()
    initial = {
        "start_date": today - timedelta(days=29),
        "end_date": today,
    }

    if "start_date" in query_params or "end_date" in query_params:
        date_form = ReportDateRangeForm(query_params)
        if date_form.is_valid():
            start_date = date_form.cleaned_data["start_date"]
            end_date = date_form.cleaned_data["end_date"]
            progress = get_child_progress(child, start_date, end_date)
        else:
            start_date = end_date = progress = None
    else:
        date_form = ReportDateRangeForm(initial=initial)
        start_date = initial["start_date"]
        end_date = initial["end_date"]
        progress = get_child_progress(child, start_date, end_date)

    return {
        "date_form": date_form,
        "start_date": start_date,
        "end_date": end_date,
        "progress": progress,
    }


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


class ProgressReportAccessMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        user = self.request.user
        return user.is_approved and user.role in (Role.TEACHER, Role.PARENT, Role.ADMIN)

    def get_child(self):
        children = Child.objects.select_related("classroom")
        if self.request.user.role == Role.TEACHER:
            children = children.filter(classroom__teacher=self.request.user)
        elif self.request.user.role == Role.PARENT:
            children = children.filter(parent=self.request.user)
        return get_object_or_404(children, pk=self.kwargs["child_pk"])


class ChildProgressReportView(ProgressReportAccessMixin, TemplateView):
    template_name = "reports/child_progress_report.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        child = self.get_child()
        report_data = get_progress_report_data(child, self.request.GET)

        chart_data = {
            "trend_labels": [],
            "trend_scores": [],
            "category_labels": [],
            "category_scores": [],
        }
        if report_data["progress"] is not None:
            chart_data = {
                "trend_labels": [
                    trend_date.isoformat()
                    for trend_date, _ in report_data["progress"]["score_trend"]
                ],
                "trend_scores": [score for _, score in report_data["progress"]["score_trend"]],
                "category_labels": list(report_data["progress"]["average_score_per_category"]),
                "category_scores": list(
                    report_data["progress"]["average_score_per_category"].values()
                ),
            }

        context.update(
            {
                "child": child,
                **report_data,
                "chart_data": chart_data,
            }
        )
        return context


class ChildProgressPdfView(ProgressReportAccessMixin, TemplateView):
    def get(self, request, *args, **kwargs):
        child = self.get_child()
        report_data = get_progress_report_data(child, request.GET)
        if report_data["progress"] is None:
            return HttpResponseBadRequest("Enter a valid report start and end date.")

        pdf_content = build_progress_report_pdf(
            child=child,
            start_date=report_data["start_date"],
            end_date=report_data["end_date"],
            progress=report_data["progress"],
            school_name=settings.REPORT_SCHOOL_NAME,
        )
        child_slug = slugify(child.full_name) or f"child-{child.pk}"
        filename = f"progress_{child_slug}_{report_data['end_date'].isoformat()}.pdf"
        response = HttpResponse(pdf_content, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
