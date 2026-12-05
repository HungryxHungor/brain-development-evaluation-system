from django.core.exceptions import PermissionDenied
from django.db.models import Count, ProtectedError, Q

from accounts.models import ApprovalStatus, Role, User
from activities.models import Activity, ActivityCategory
from children.models import AgeGroup, Child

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