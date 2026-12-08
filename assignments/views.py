from django.shortcuts import render

from datetime import date as date_cls
from .forms import AssignmentForm, ClassroomAssignmentForm
from .services import assign_activities_to_classroom
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.generic import DeleteView, FormView, TemplateView

from accounts.permissions import TeacherRequiredMixin

from .forms import AssignmentForm
from .models import DailyAssignment
from .services import (
    MAX_PER_DAY,
    assign_activities,
    children_for_teacher,
    delete_assignment,
    evaluated_assignment_ids,
    get_assignments_for_child,
)


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_date(value):
    try:
        return date_cls.fromisoformat(value) if value else timezone.localdate()
    except ValueError:
        return timezone.localdate()


def _child_day_url(child, date):
    return f"{reverse('assignments:child_day', args=[child.pk])}?date={date.isoformat()}"


class AssignmentCreateView(TeacherRequiredMixin, FormView):
    template_name = "assignments/assign_form.html"
    form_class = AssignmentForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["teacher"] = self.request.user
        return kwargs

    def get_initial(self):
        initial = {"date": _parse_date(self.request.GET.get("date"))}
        child_id = _to_int(self.request.GET.get("child"))
        activity_id = _to_int(self.request.GET.get("activity"))
        if child_id:
            initial["child"] = child_id
        if activity_id:
            initial["activities"] = [activity_id]
        return initial

    def form_valid(self, form):
        child = form.cleaned_data["child"]
        date = form.cleaned_data["date"]
        try:
            assign_activities(child, form.cleaned_data["activities"], date, self.request.user)
        except ValidationError as exc:
            form.add_error(None, exc)
            return self.form_invalid(form)
        messages.success(self.request, "Activities assigned.")
        return redirect(_child_day_url(child, date))


class ChildDayAssignmentsView(TeacherRequiredMixin, TemplateView):
    template_name = "assignments/child_day.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        child = get_object_or_404(children_for_teacher(self.request.user), pk=self.kwargs["child_id"])
        date = _parse_date(self.request.GET.get("date"))
        assignments = list(get_assignments_for_child(child, date))
        context.update(
            child=child,
            date=date,
            assignments=assignments,
            evaluated_ids=evaluated_assignment_ids(assignments),
            max_per_day=MAX_PER_DAY,
            can_add_more=len(assignments) < MAX_PER_DAY,
        )
        return context


class AssignmentDeleteView(TeacherRequiredMixin, DeleteView):
    model = DailyAssignment
    template_name = "assignments/assignment_confirm_delete.html"

    def get_queryset(self):
        return DailyAssignment.objects.filter(
            child__classroom__teacher=self.request.user
        ).select_related("child", "child__classroom", "activity")

    def form_valid(self, form):
        assignment = self.object
        child, date = assignment.child, assignment.date
        try:
            delete_assignment(assignment, self.request.user)
        except ValidationError as exc:
            messages.error(self.request, " ".join(exc.messages))
        else:
            messages.success(self.request, "Assignment deleted.")
        return redirect(_child_day_url(child, date))

class ClassroomAssignmentCreateView(TeacherRequiredMixin, FormView):
    template_name = "assignments/assign_classroom_form.html"
    form_class = ClassroomAssignmentForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["teacher"] = self.request.user
        return kwargs

    def get_initial(self):
        initial = {"date": _parse_date(self.request.GET.get("date"))}
        room_id = _to_int(self.request.GET.get("classroom"))
        activity_id = _to_int(self.request.GET.get("activity"))
        if room_id:
            initial["classroom"] = room_id
        if activity_id:
            initial["activities"] = [activity_id]
        return initial

    def form_valid(self, form):
        try:
            result = assign_activities_to_classroom(
                form.cleaned_data["classroom"],
                form.cleaned_data["activities"],
                form.cleaned_data["date"],
                self.request.user,
            )
        except ValidationError as exc:
            form.add_error(None, exc)
            return self.form_invalid(form)
        if result["assigned"]:
            messages.success(
                self.request, f"Activities assigned to {len(result['assigned'])} child(ren)."
            )
        for child, reason in result["skipped"]:
            messages.warning(self.request, f"Skipped {child.full_name}: {reason}")
        return redirect("children:child_list")

