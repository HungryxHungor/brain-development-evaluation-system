from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import ListView

from accounts.permissions import TeacherRequiredMixin
from assignments.models import DailyAssignment

from .forms import AssignmentDateForm, EvaluationForm
from .models import Evaluation
from .services import submit_evaluation


class TeacherAssignmentListView(TeacherRequiredMixin, ListView):
    template_name = "evaluations/teacher_assignments.html"
    context_object_name = "assignments"

    def get_queryset(self):
        if "date" in self.request.GET:
            self.date_form = AssignmentDateForm(self.request.GET)
            self.selected_date = (
                self.date_form.cleaned_data["date"] if self.date_form.is_valid() else None
            )
        else:
            self.selected_date = timezone.localdate()
            self.date_form = AssignmentDateForm(initial={"date": self.selected_date})

        if self.selected_date is None:
            return DailyAssignment.objects.none()

        return (
            DailyAssignment.objects.filter(
                child__classroom__teacher=self.request.user,
                date=self.selected_date,
            )
            .select_related("child", "activity", "evaluation")
            .order_by("child__full_name", "activity__title")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["date_form"] = self.date_form
        context["selected_date"] = self.selected_date
        return context


class EvaluationUpdateView(TeacherRequiredMixin, View):
    template_name = "evaluations/evaluation_form.html"

    def get_assignment(self):
        return get_object_or_404(
            DailyAssignment.objects.select_related("child", "child__classroom", "activity"),
            pk=self.kwargs["pk"],
            child__classroom__teacher=self.request.user,
        )

    @staticmethod
    def get_existing_evaluation(assignment):
        try:
            return assignment.evaluation
        except Evaluation.DoesNotExist:
            return None

    def render_form(self, assignment, form):
        return render(
            self.request,
            self.template_name,
            {
                "assignment": assignment,
                "form": form,
                "is_editing": self.get_existing_evaluation(assignment) is not None,
            },
        )

    def get(self, request, *args, **kwargs):
        assignment = self.get_assignment()
        evaluation = self.get_existing_evaluation(assignment)
        return self.render_form(assignment, EvaluationForm(instance=evaluation))

    def post(self, request, *args, **kwargs):
        assignment = self.get_assignment()
        evaluation = self.get_existing_evaluation(assignment)
        form = EvaluationForm(request.POST, instance=evaluation)
        if not form.is_valid():
            return self.render_form(assignment, form)

        submit_evaluation(
            teacher=request.user,
            assignment=assignment,
            data=form.cleaned_data,
        )
        messages.success(request, "Evaluation saved.")
        return redirect(f"{reverse('evaluations:today')}?date={assignment.date.isoformat()}")
