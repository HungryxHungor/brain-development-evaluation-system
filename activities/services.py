from django.db.models import Q

from .models import Activity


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