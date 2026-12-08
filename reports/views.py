from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseServerError
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.text import slugify
from django.views.generic import ListView, TemplateView, View
from xhtml2pdf import pisa

from accounts.models import Role
from accounts.permissions import ParentRequiredMixin
from assignments.models import DailyAssignment
from children.models import Child

from .forms import ReportDateForm, ReportDateRangeForm
from .pdf import build_score_chart_data_uri
from .services import get_child_progress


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

    def get_progress_report_data(self):
        child = self.get_child()
        today = timezone.localdate()
        initial = {
            "start_date": today - timedelta(days=29),
            "end_date": today,
        }

        if "start_date" in self.request.GET or "end_date" in self.request.GET:
            date_form = ReportDateRangeForm(self.request.GET)
            if date_form.is_valid():
                start_date = date_form.cleaned_data["start_date"]
                end_date = date_form.cleaned_data["end_date"]
                progress = get_child_progress(child, start_date, end_date)
            else:
                start_date = end_date = None
                progress = None
        else:
            date_form = ReportDateRangeForm(initial=initial)
            start_date = initial["start_date"]
            end_date = initial["end_date"]
            progress = get_child_progress(child, start_date, end_date)

        return child, date_form, progress, start_date, end_date


class ChildProgressReportView(ProgressReportAccessMixin, TemplateView):
    template_name = "reports/child_progress_report.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        child, date_form, progress, start_date, end_date = self.get_progress_report_data()

        chart_data = {
            "trend_labels": [],
            "trend_scores": [],
            "category_labels": [],
            "category_scores": [],
        }
        if progress is not None:
            chart_data = {
                "trend_labels": [trend_date.isoformat() for trend_date, _ in progress["score_trend"]],
                "trend_scores": [score for _, score in progress["score_trend"]],
                "category_labels": list(progress["average_score_per_category"]),
                "category_scores": list(progress["average_score_per_category"].values()),
            }

        context.update(
            {
                "child": child,
                "date_form": date_form,
                "progress": progress,
                "chart_data": chart_data,
                "report_start_date": start_date,
                "report_end_date": end_date,
            }
        )
        return context


class ChildProgressReportPDFView(ProgressReportAccessMixin, View):
    def get(self, request, *args, **kwargs):
        child, _, progress, start_date, end_date = self.get_progress_report_data()
        if progress is None:
            return HttpResponseBadRequest("Please provide a valid report date range.")

        generated_date = timezone.localdate()
        context = {
            "child": child,
            "progress": progress,
            "start_date": start_date,
            "end_date": end_date,
            "generated_date": generated_date,
            "school_name": settings.REPORT_SCHOOL_NAME,
            "score_chart_data_uri": build_score_chart_data_uri(progress["score_trend"]),
        }
        html = render_to_string("reports/child_progress_report_pdf.html", context, request=request)
        pdf_buffer = BytesIO()
        result = pisa.CreatePDF(html, dest=pdf_buffer, encoding="utf-8")
        if result.err:
            return HttpResponseServerError("Unable to generate the progress report PDF.")

        filename_child = slugify(child.full_name) or f"child-{child.pk}"
        response = HttpResponse(pdf_buffer.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = (
            f'attachment; filename="progress_{filename_child}_{generated_date:%Y-%m-%d}.pdf"'
        )
        return response
