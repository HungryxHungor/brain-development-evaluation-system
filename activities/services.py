from django.db.models import Q

from .models import Activity
from django.core.exceptions import PermissionDenied


def activities_visible_to(user):
    """Ownership filtering for every activity queryset."""
    base = Activity.objects.select_related("category")
    if user.role == "ADMIN":
        return base
    if user.role == "TEACHER":
        return base.exclude(status=Activity.Status.REMOVED).filter(
            Q(status=Activity.Status.APPROVED) | Q(created_by=user)
        )
    return base.none()


def admin_editable_activities():
    return (
        Activity.objects.filter(source_type=Activity.SourceType.LIBRARY)
        .exclude(status=Activity.Status.REMOVED)
    )


def filter_activities(qs, q="", category=None, age_group=None):
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q))
    if category is not None:
        qs = qs.filter(category=category)
    if age_group is not None:
        qs = qs.filter(age_group=age_group)
    return qs.order_by("age_group", "title", "pk")


def save_library_activity(activity, admin_user):
    """Admin-created/edited activities are always LIBRARY + APPROVED."""
    activity.source_type = Activity.SourceType.LIBRARY
    activity.status = Activity.Status.APPROVED
    if activity.pk is None:
        activity.created_by = admin_user
    activity.save()
    return activity



TEACHER_EDITABLE_STATUSES = (Activity.Status.DRAFT, Activity.Status.PENDING)


def resolve_source_type(reference_url):
    """INTERNET if a reference URL is given, otherwise TEACHER."""
    return Activity.SourceType.INTERNET if reference_url else Activity.SourceType.TEACHER


def get_my_activities(teacher):
    """Ownership filter: only activities created by this teacher (all statuses)."""
    return (
        Activity.objects.filter(created_by=teacher)
        .select_related("category")
        .order_by("-id")
    )


def can_teacher_edit(activity, teacher):
    return (
        activity.created_by_id == teacher.id
        and activity.status in TEACHER_EDITABLE_STATUSES
    )


def create_teacher_activity(*, teacher, data):
    """data: form.cleaned_data. Always PENDING; source_type derived from URL."""
    data = dict(data)
    url = data.get("reference_url") or None
    data["reference_url"] = url
    return Activity.objects.create(
        created_by=teacher,
        source_type=resolve_source_type(url),
        status=Activity.Status.PENDING,
        **data,
    )


def update_teacher_activity(*, activity, teacher, data):
    """Only the owner, only while DRAFT or PENDING. Status is left unchanged."""
    if not can_teacher_edit(activity, teacher):
        raise PermissionDenied("This activity can no longer be edited.")
    data = dict(data)
    url = data.get("reference_url") or None
    data["reference_url"] = url
    for field, value in data.items():
        setattr(activity, field, value)
    activity.source_type = resolve_source_type(url)
    activity.save()
    return activity


def get_activities_usable_by_teacher(teacher):
    """
    Activities a teacher may assign: all APPROVED, plus their own PENDING ones.
    Other teachers' PENDING activities are excluded until the admin approves.
    (For assignments/ and the library to import.)
    """
    return Activity.objects.filter(
        Q(status=Activity.Status.APPROVED)
        | Q(created_by=teacher, status=Activity.Status.PENDING)
    )