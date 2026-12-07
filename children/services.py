from django.contrib.auth import get_user_model
from django.db.models import Count, Q

from .models import Child, Classroom

ADMIN = "ADMIN"
TEACHER = "TEACHER"
PARENT = "PARENT"
APPROVED = "APPROVED"


def _role(user):
    return getattr(user, "role", None) if user.is_authenticated else None


def classrooms_for_user(user):
    """Ownership filter: admin sees all, teacher sees own, others none."""
    qs = Classroom.objects.select_related("teacher").annotate(child_count=Count("children"))
    role = _role(user)
    if role == ADMIN:
        return qs.order_by("name")
    if role == TEACHER:
        return qs.filter(teacher=user).order_by("name")
    return qs.none()


def children_for_user(user):
    qs = Child.objects.select_related("classroom", "parent")
    role = _role(user)
    if role == ADMIN:
        return qs.order_by("full_name")
    if role == TEACHER:
        return qs.filter(classroom__teacher=user).order_by("full_name")
    return qs.none()


def approved_parents(include_pk=None):
    """Parents selectable in the child form. include_pk keeps an already
    linked parent visible on edit even if their status later changed."""
    User = get_user_model()
    cond = Q(role=PARENT, approval_status=APPROVED)
    if include_pk:
        cond |= Q(pk=include_pk)
    return User.objects.filter(cond).order_by("full_name", "username")


def approved_teachers():
    User = get_user_model()
    return User.objects.filter(role=TEACHER, approval_status=APPROVED).order_by("full_name", "username")


def assign_default_teacher(classroom, user):
    """A teacher creating a classroom always owns it."""
    if _role(user) == TEACHER:
        classroom.teacher = user
    return classroom


def child_age_group(child):
    """CORE.md rule: a child's age group comes from the classroom."""
    return child.classroom.age_group