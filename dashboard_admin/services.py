from django.core.exceptions import PermissionDenied
from django.db.models import Count, ProtectedError, Avg, Count, F, Q

from accounts.models import ApprovalStatus, Role, User
from activities.models import Activity, ActivityCategory
from children.models import AgeGroup, Child, Classroom
from evaluations.models import Evaluation
from assignments.models import DailyAssignment

import csv
from datetime import date, datetime, timedelta
from django.db.models.functions import TruncDate, TruncWeek
from django.utils import timezone





QUEUE_ROLES = [Role.TEACHER.value, Role.PARENT.value]
CATEGORY_NAME_MAX_LENGTH = 100
AGE_GROUP_CHOICES = [(str(value), label) for value, label in AgeGroup.choices]
AGE_GROUP_VALUES = [value for value, _ in AGE_GROUP_CHOICES]


class ContentActionError(Exception):
    """A rule blocked a category or activity action. str(exc) is shown to the admin."""


def _require_admin(actor):
    if not (actor.is_authenticated and actor.is_approved and actor.role == Role.ADMIN):
        raise PermissionDenied("Only administrators can manage categories and activities.")


# ---------------------------------------------------------------- dashboard + accounts queries

def get_dashboard_counts() -> dict:
    """All values are 0 when the tables are empty."""
    return {
        "pending_registrations": User.objects.filter(
            approval_status=ApprovalStatus.PENDING
        ).count(),
        "approved_teachers": User.objects.filter(
            role=Role.TEACHER, approval_status=ApprovalStatus.APPROVED
        ).count(),
        "approved_parents": User.objects.filter(
            role=Role.PARENT, approval_status=ApprovalStatus.APPROVED
        ).count(),
        "total_children": Child.objects.count(),
        "pending_activities": Activity.objects.filter(status=Activity.Status.PENDING).count(),
    }


def clean_choice(value, allowed) -> str:
    """Return value if it is an allowed filter value, else '' (filter ignored)."""
    return value if value in allowed else ""


def get_pending_registrations(role=None):
    queryset = User.objects.filter(approval_status=ApprovalStatus.PENDING)
    role = clean_choice(role, QUEUE_ROLES)
    if role:
        queryset = queryset.filter(role=role)
    return queryset.order_by("date_joined")


def filter_users(search="", role="", approval_status=""):
    queryset = User.objects.all()
    search = (search or "").strip()
    if search:
        queryset = queryset.filter(
            Q(username__icontains=search) | Q(full_name__icontains=search)
        )
    role = clean_choice(role, Role.values)
    if role:
        queryset = queryset.filter(role=role)
    approval_status = clean_choice(approval_status, ApprovalStatus.values)
    if approval_status:
        queryset = queryset.filter(approval_status=approval_status)
    return queryset.order_by("-date_joined")


# ---------------------------------------------------------------- categories

def get_categories_with_counts():
    """Every category with activity_count (all statuses, REMOVED included)."""
    return ActivityCategory.objects.annotate(activity_count=Count("activities")).order_by("name")


def _clean_category_name(name, exclude_pk=None) -> str:
    name = " ".join((name or "").split())
    if not name:
        raise ContentActionError("Category name is required.")
    if len(name) > CATEGORY_NAME_MAX_LENGTH:
        raise ContentActionError(
            f"Category name must be at most {CATEGORY_NAME_MAX_LENGTH} characters."
        )
    duplicates = ActivityCategory.objects.filter(name__iexact=name)
    if exclude_pk is not None:
        duplicates = duplicates.exclude(pk=exclude_pk)
    if duplicates.exists():
        raise ContentActionError(f'A category named "{name}" already exists.')
    return name


def create_category(actor, name):
    _require_admin(actor)
    return ActivityCategory.objects.create(name=_clean_category_name(name))


def rename_category(actor, category, name):
    _require_admin(actor)
    new_name = _clean_category_name(name, exclude_pk=category.pk)
    if new_name == category.name:
        raise ContentActionError("The category already has that name.")
    category.name = new_name
    category.save(update_fields=["name"])
    return category


def delete_category(actor, category):
    """Hard delete, allowed only when no activity (of any status) uses the category."""
    _require_admin(actor)
    count = category.activities.count()
    if count:
        noun = "activity" if count == 1 else "activities"
        raise ContentActionError(
            f'"{category.name}" cannot be deleted because it has {count} {noun}. '
            "Removed activities count too; reassign them to another category first."
        )
    try:
        category.delete()
    except ProtectedError:  # an activity was added between the check and the delete
        raise ContentActionError(
            f'"{category.name}" cannot be deleted because activities use it.'
        )


# ---------------------------------------------------------------- activity queries

def get_activity_queryset():
    return Activity.objects.select_related("category", "created_by")


def get_pending_activities():
    return get_activity_queryset().filter(status=Activity.Status.PENDING).order_by("id")


def count_pending_activities() -> int:
    return Activity.objects.filter(status=Activity.Status.PENDING).count()


def clean_category_filter(value) -> str:
    """Category filter is a numeric id; anything else is ignored."""
    value = (value or "").strip()
    return value if value.isascii() and value.isdigit() and len(value) <= 9 else ""


def filter_activities(search="", status="", category="", age_group="", source_type=""):
    queryset = get_activity_queryset()
    search = (search or "").strip()
    if search:
        queryset = queryset.filter(title__icontains=search)
    status = clean_choice(status, Activity.Status.values)
    if status:
        queryset = queryset.filter(status=status)
    category = clean_category_filter(category)
    if category:
        queryset = queryset.filter(category_id=int(category))
    age_group = clean_choice(age_group, AGE_GROUP_VALUES)
    if age_group:
        queryset = queryset.filter(age_group=int(age_group))
    source_type = clean_choice(source_type, Activity.SourceType.values)
    if source_type:
        queryset = queryset.filter(source_type=source_type)
    return queryset.order_by("-id")


# ---------------------------------------------------------------- activity moderation

def _status_label(activity) -> str:
    return activity.get_status_display().lower()


def _transition(actor, activity, *, allowed, new_status, error):
    _require_admin(actor)
    if activity.status not in allowed:
        raise ContentActionError(error)
    changed = Activity.objects.filter(pk=activity.pk, status__in=allowed).update(
        status=new_status
    )
    if not changed:
        raise ContentActionError(
            f'"{activity.title}" was changed by someone else. Reload the page and try again.'
        )
    activity.status = new_status
    return activity


def approve_activity(actor, activity):
    """PENDING -> APPROVED."""
    return _transition(
        actor, activity,
        allowed=(Activity.Status.PENDING,), new_status=Activity.Status.APPROVED,
        error=f'Only pending activities can be approved. "{activity.title}" is {_status_label(activity)}.',
    )


def reject_activity(actor, activity):
    """PENDING -> DRAFT."""
    return _transition(
        actor, activity,
        allowed=(Activity.Status.PENDING,), new_status=Activity.Status.DRAFT,
        error=f'Only pending activities can be rejected. "{activity.title}" is {_status_label(activity)}.',
    )


def remove_activity(actor, activity):
    """DRAFT / PENDING / APPROVED -> REMOVED (soft delete)."""
    return _transition(
        actor, activity,
        allowed=(Activity.Status.DRAFT, Activity.Status.PENDING, Activity.Status.APPROVED),
        new_status=Activity.Status.REMOVED,
        error=f'"{activity.title}" is already removed.',
    )


def restore_activity(actor, activity):
    """REMOVED -> APPROVED."""
    return _transition(
        actor, activity,
        allowed=(Activity.Status.REMOVED,), new_status=Activity.Status.APPROVED,
        error=f'Only removed activities can be restored. "{activity.title}" is {_status_label(activity)}.',
    )


DAILY_DAYS = 30
WEEKLY_WEEKS = 8
MAX_DAILY_SPAN = 366
MAX_WEEKLY_SPAN = 104

DISCLAIMER = "This report supports teacher observation and is not a clinical or diagnostic assessment."


# ---------- helpers ----------

def _assignments(date_from, date_to):
    qs = DailyAssignment.objects.all()
    if date_from:
        qs = qs.filter(date__gte=date_from)
    if date_to:
        qs = qs.filter(date__lte=date_to)
    return qs


def _evaluations(date_from, date_to):
    qs = Evaluation.objects.all()
    if date_from:
        qs = qs.filter(evaluated_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(evaluated_at__date__lte=date_to)
    return qs


def _choice_rows(choices, counts):
    return [{"value": v, "label": str(label), "count": counts.get(v, 0)} for v, label in choices]


def _monday(d):
    return d - timedelta(days=d.weekday())


def _as_date(value):
    return value.date() if isinstance(value, datetime) else value


def _round(value, digits=2):
    return round(float(value), digits) if value is not None else 0.0


# ---------- summary ----------

def get_user_stats():
    counts = {
        (r["role"], r["approval_status"]): r["n"]
        for r in User.objects.values("role", "approval_status").annotate(n=Count("id")).order_by()
    }
    statuses = [str(label) for _, label in ApprovalStatus.choices]
    rows = []
    column_totals = [0] * len(ApprovalStatus.choices)
    for role_value, role_label in Role.choices:
        cells = [counts.get((role_value, s), 0) for s, _ in ApprovalStatus.choices]
        rows.append({"label": str(role_label), "cells": cells, "total": sum(cells)})
        column_totals = [a + b for a, b in zip(column_totals, cells)]
    return {
        "statuses": statuses,
        "rows": rows,
        "total_row": {"label": "All roles", "cells": column_totals, "total": sum(column_totals)},
        "total": sum(column_totals),
    }


def get_summary(date_from=None, date_to=None):
    assignments = _assignments(date_from, date_to)
    assignments_total = assignments.count()
    evaluated_assignments = assignments.filter(evaluation__isnull=False).count()
    completion_rate = (
        round(100.0 * evaluated_assignments / assignments_total, 1) if assignments_total else 0.0
    )
    eval_agg = _evaluations(date_from, date_to).aggregate(total=Count("id"), avg=Avg("score"))

    by_source = dict(
        Activity.objects.values_list("source_type").annotate(n=Count("id")).order_by()
    )
    by_status = dict(Activity.objects.values_list("status").annotate(n=Count("id")).order_by())

    return {
        "children_total": Child.objects.count(),
        "classrooms_total": Classroom.objects.count(),
        "activities_total": Activity.objects.count(),
        "activities_by_source": _choice_rows(Activity.SourceType.choices, by_source),
        "activities_by_status": _choice_rows(Activity.Status.choices, by_status),
        "assignments_total": assignments_total,
        "evaluated_assignments": evaluated_assignments,
        "evaluations_total": eval_agg["total"] or 0,
        "avg_score": _round(eval_agg["avg"]),
        "completion_rate": completion_rate,
    }


# ---------- charts ----------

def get_daily_activity(date_from=None, date_to=None):
    end = date_to or timezone.localdate()
    start = date_from or end - timedelta(days=DAILY_DAYS - 1)
    if start > end:
        end = start
    start = max(start, end - timedelta(days=MAX_DAILY_SPAN - 1))

    a_counts = {
        r["date"]: r["n"]
        for r in DailyAssignment.objects.filter(date__range=(start, end))
        .values("date").annotate(n=Count("id")).order_by()
    }
    e_counts = {
        r["d"]: r["n"]
        for r in Evaluation.objects.filter(evaluated_at__date__range=(start, end))
        .annotate(d=TruncDate("evaluated_at")).values("d").annotate(n=Count("id")).order_by()
    }
    labels, assignments, evaluations = [], [], []
    day = start
    while day <= end:
        labels.append(day.isoformat())
        assignments.append(a_counts.get(day, 0))
        evaluations.append(e_counts.get(day, 0))
        day += timedelta(days=1)
    return {"labels": labels, "assignments": assignments, "evaluations": evaluations}


def get_weekly_registrations(date_from=None, date_to=None):
    end = date_to or timezone.localdate()
    end_monday = _monday(end)
    start_monday = (
        _monday(date_from) if date_from else end_monday - timedelta(weeks=WEEKLY_WEEKS - 1)
    )
    if start_monday > end_monday:
        start_monday = end_monday
    start_monday = max(start_monday, end_monday - timedelta(weeks=MAX_WEEKLY_SPAN - 1))
    lower = date_from if date_from else start_monday

    counts = {
        _as_date(r["week"]): r["n"]
        for r in User.objects.exclude(role=Role.ADMIN)
        .filter(date_joined__date__gte=lower, date_joined__date__lte=end)
        .annotate(week=TruncWeek("date_joined")).values("week").annotate(n=Count("id")).order_by()
    }
    labels, values = [], []
    week = start_monday
    while week <= end_monday:
        labels.append(week.isoformat())
        values.append(counts.get(week, 0))
        week += timedelta(weeks=1)
    return {"labels": labels, "values": values}


def get_activities_per_category():
    qs = ActivityCategory.objects.annotate(n=Count("activities")).order_by("name")
    return {"labels": [c.name for c in qs], "values": [c.n for c in qs]}


def get_avg_score_per_category(date_from=None, date_to=None):
    rows = (
        _evaluations(date_from, date_to)
        .values(category=F("assignment__activity__category__name"))
        .annotate(avg=Avg("score"), n=Count("id"))
        .order_by("category")
    )
    rows = list(rows)
    return {
        "labels": [r["category"] for r in rows],
        "values": [_round(r["avg"]) for r in rows],
    }


# ---------- tables ----------

def get_top_activities(date_from=None, date_to=None, limit=5):
    q = Q()
    if date_from:
        q &= Q(assignments__date__gte=date_from)
    if date_to:
        q &= Q(assignments__date__lte=date_to)
    qs = (
        Activity.objects.select_related("category")
        .annotate(n=Count("assignments", filter=q or None))
        .filter(n__gt=0)
        .order_by("-n", "title")[:limit]
    )
    return [
        {
            "title": a.title,
            "category": a.category.name,
            "age_group": a.age_group,
            "status": a.get_status_display(),
            "count": a.n,
        }
        for a in qs
    ]


def get_evaluations_per_teacher(date_from=None, date_to=None):
    path = "classrooms__children__assignments__evaluation"
    q = Q()
    if date_from:
        q &= Q(**{f"{path}__evaluated_at__date__gte": date_from})
    if date_to:
        q &= Q(**{f"{path}__evaluated_at__date__lte": date_to})
    teachers = (
        User.objects.filter(role=Role.TEACHER)
        .annotate(
            eval_count=Count(path, filter=q or None, distinct=True),
            avg_score=Avg(f"{path}__score", filter=q or None),
        )
        .order_by("-eval_count", "full_name", "username")
    )
    return [
        {
            "name": t.full_name or t.username,
            "count": t.eval_count,
            "avg_score": _round(t.avg_score),
        }
        for t in teachers
    ]


# ---------- page context ----------

def build_statistics(date_from=None, date_to=None):
    return {
        "users": get_user_stats(),
        "summary": get_summary(date_from, date_to),
        "top_activities": get_top_activities(date_from, date_to),
        "teacher_rows": get_evaluations_per_teacher(date_from, date_to),
        "chart_data": {
            "daily": get_daily_activity(date_from, date_to),
            "categoryCounts": get_activities_per_category(),
            "categoryScores": get_avg_score_per_category(date_from, date_to),
            "registrations": get_weekly_registrations(date_from, date_to),
        },
    }


# ---------- CSV ----------

def _csv_safe(value):
    """Neutralise spreadsheet formula injection in user-supplied text."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def write_stats_csv(file_obj, date_from=None, date_to=None):
    summary = get_summary(date_from, date_to)
    users = get_user_stats()
    teachers = get_evaluations_per_teacher(date_from, date_to)
    w = csv.writer(file_obj)

    w.writerow(["Platform usage statistics"])
    w.writerow(["Generated", timezone.localdate().isoformat()])
    w.writerow(["Date from", date_from.isoformat() if date_from else "all time"])
    w.writerow(["Date to", date_to.isoformat() if date_to else "all time"])
    w.writerow(["Note", DISCLAIMER])
    w.writerow([])

    w.writerow(["Summary"])
    w.writerow(["Metric", "Value"])
    for role_row in users["rows"] + [users["total_row"]]:
        for status, count in zip(users["statuses"], role_row["cells"]):
            w.writerow([f"Users: {role_row['label']} / {status}", count])
        w.writerow([f"Users: {role_row['label']} / Total", role_row["total"]])
    w.writerow(["Children", summary["children_total"]])
    w.writerow(["Classrooms", summary["classrooms_total"]])
    w.writerow(["Activities (total)", summary["activities_total"]])
    for row in summary["activities_by_source"]:
        w.writerow([f"Activities by source: {row['label']}", row["count"]])
    for row in summary["activities_by_status"]:
        w.writerow([f"Activities by status: {row['label']}", row["count"]])
    w.writerow(["Assignments", summary["assignments_total"]])
    w.writerow(["Evaluations", summary["evaluations_total"]])
    w.writerow(["Average score (0-10)", summary["avg_score"]])
    w.writerow(["Completion rate (%)", summary["completion_rate"]])
    w.writerow([])

    w.writerow(["Evaluations per teacher"])
    w.writerow(["Teacher", "Evaluations", "Average score"])
    for t in teachers:
        w.writerow([_csv_safe(t["name"]), t["count"], t["avg_score"]])