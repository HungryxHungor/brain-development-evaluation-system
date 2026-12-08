from datetime import date as date_cls
from children.models import Child, Classroom
from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q

from activities.models import Activity
from children.models import Child

from .models import DailyAssignment

MIN_PER_DAY = 2
MAX_PER_DAY = 3


# ---------- ownership-filtered selectors ----------

def children_for_teacher(teacher):
    return (
        Child.objects.filter(classroom__teacher=teacher)
        .select_related("classroom")
        .order_by("full_name")
    )


def activities_for_teacher(teacher):
    """APPROVED activities, plus the teacher's own (never REMOVED)."""
    return (
        Activity.objects.filter(Q(status="APPROVED") | Q(created_by=teacher))
        .exclude(status="REMOVED")
        .select_related("category")
        .order_by("age_group", "title")
    )


def get_assignments_for_child(child, date_range=None):
    """
    For Member C. date_range: None, a single date, or (start, end) inclusive
    (either bound may be None). Caller must already have checked that the
    requesting user may see this child.
    """
    qs = DailyAssignment.objects.filter(child=child).select_related(
        "activity", "activity__category", "assigned_by"
    )
    if date_range is not None:
        if isinstance(date_range, (tuple, list)):
            start, end = date_range
        else:
            start = end = date_range
        if start:
            qs = qs.filter(date__gte=start)
        if end:
            qs = qs.filter(date__lte=end)
    return qs.order_by("date", "id")


def evaluated_assignment_ids(assignments):
    try:
        Evaluation = apps.get_model("evaluations", "Evaluation")
    except LookupError:
        return set()
    ids = [a.pk for a in assignments]
    return set(
        Evaluation.objects.filter(assignment_id__in=ids).values_list("assignment_id", flat=True)
    )


def has_evaluation(assignment):
    return assignment.pk in evaluated_assignment_ids([assignment])


# ---------- rule checks ----------

def _check_teacher_owns_child(child, teacher):
    if getattr(teacher, "role", None) != "TEACHER" or child.classroom.teacher_id != teacher.pk:
        raise ValidationError(
            "You can only assign activities to children in your own classroom."
        )


def _check_activity_allowed(activity, teacher):
    allowed = activity.status != "REMOVED" and (
        activity.status == "APPROVED" or activity.created_by_id == teacher.pk
    )
    if not allowed:
        raise ValidationError(
            f"Activity {activity.title} is not available to you "
            "(it must be approved or created by you)."
        )


def _check_age_rule(child, activity):
    child_age = child.classroom.age_group
    if activity.age_group != child_age:
        raise ValidationError(
            f"Activity {activity.title} is for age group {activity.age_group}, "
            f"but {child.full_name} is in an age group {child_age} classroom."
        )
def classrooms_for_teacher(teacher):
    return Classroom.objects.filter(teacher=teacher).order_by("name")


@transaction.atomic
def _noop():  # placeholder removed below
    pass

# ---------- commands ----------

@transaction.atomic
def assign_activity(child, activity, date, teacher):
    _check_teacher_owns_child(child, teacher)
    _check_activity_allowed(activity, teacher)
    _check_age_rule(child, activity)

    if DailyAssignment.objects.filter(child=child, activity=activity, date=date).exists():
        raise ValidationError(
            f"{activity.title} is already assigned to {child.full_name} on {date}."
        )

    count = DailyAssignment.objects.filter(child=child, date=date).count()
    if count >= MAX_PER_DAY:
        raise ValidationError(
            f"{child.full_name} already has {count} assignments on {date} "
            f"(maximum is {MAX_PER_DAY})."
        )

    try:
        with transaction.atomic():
            return DailyAssignment.objects.create(
                child=child, activity=activity, date=date, assigned_by=teacher
            )
    except IntegrityError:
        raise ValidationError(
            f"{activity.title} is already assigned to {child.full_name} on {date}."
        )


@transaction.atomic
def assign_activities(child, activities, date, teacher):
    """All-or-nothing batch. Total for the day after saving must be 2..3."""
    _check_teacher_owns_child(child, teacher)
    activities = list(dict.fromkeys(activities))  # dedupe, keep order
    if not activities:
        raise ValidationError("Select at least one activity.")

    existing = DailyAssignment.objects.filter(child=child, date=date).count()
    if existing + len(activities) < MIN_PER_DAY:
        raise ValidationError(
            f"Assign at least {MIN_PER_DAY} activities per child per day."
        )
    return [assign_activity(child, a, date, teacher) for a in activities]


@transaction.atomic
def delete_assignment(assignment, teacher):
    _check_teacher_owns_child(assignment.child, teacher)
    if has_evaluation(assignment):
        raise ValidationError(
            "This assignment cannot be deleted because it has already been evaluated."
        )
    assignment.delete()


def classrooms_for_teacher(teacher):
    return Classroom.objects.filter(teacher=teacher).order_by("name")


def assign_activities_to_classroom(classroom, activities, date, teacher):
    """
    Assign the same activities to every child in the teacher's own classroom.
    Each child goes through assign_activities (ownership, age rule, 2-3 per day).
    A child who fails is skipped. Returns {"assigned": [child, ...], "skipped": [(child, reason), ...]}.
    """
    if getattr(teacher, "role", None) != "TEACHER" or classroom.teacher_id != teacher.pk:
        raise ValidationError("You can only assign activities to your own classroom.")
    activities = list(dict.fromkeys(activities))
    if not activities:
        raise ValidationError("Select at least one activity.")
    for activity in activities:
        _check_activity_allowed(activity, teacher)
        if activity.age_group != classroom.age_group:
            raise ValidationError(
                f"Activity {activity.title} is for age group {activity.age_group}, "
                f"but {classroom.name} is an age group {classroom.age_group} classroom."
            )
    children = list(classroom.children.select_related("classroom").order_by("full_name"))
    if not children:
        raise ValidationError("This classroom has no children.")

    assigned, skipped = [], []
    for child in children:
        try:
            assign_activities(child, activities, date, teacher)
        except ValidationError as exc:
            skipped.append((child, " ".join(exc.messages)))
        else:
            assigned.append(child)
    return {"assigned": assigned, "skipped": skipped}