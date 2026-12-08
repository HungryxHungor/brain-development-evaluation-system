from django.core.exceptions import PermissionDenied

from .models import ApprovalStatus, Role

DASHBOARD_URL_NAMES = {
    Role.ADMIN: "dashboard_admin:home",
    Role.TEACHER: "accounts:teacher_dashboard",
    Role.PARENT: "accounts:parent_dashboard",
}

EDITABLE_ROLES = (Role.TEACHER, Role.PARENT)

PARENT_LINK_REMINDER = (
    "Reminder: link this parent to their child by setting the Parent field in the "
    "child form. Until then they will not see any child data."
)


class UserActionError(Exception):
    """A rule blocked the requested account action. str(exc) is shown to the admin."""


def get_dashboard_url_name(user) -> str:
    """URL name of the dashboard for the user's role (login if role is unknown)."""
    return DASHBOARD_URL_NAMES.get(user.role, "accounts:login")


def get_login_block_message(user) -> str | None:
    """Return a user-facing message if the user may not log in, else None."""
    if user.approval_status == ApprovalStatus.PENDING:
        return (
            "Your account is still waiting for administrator approval. "
            "You will be able to log in once it has been approved."
        )
    if user.approval_status == ApprovalStatus.REJECTED:
        return "Your registration was not approved. Please contact the administrator."
    return None


# ---------------------------------------------------------------- admin account management

def _require_admin(actor):
    if not (actor.is_authenticated and actor.is_approved and actor.role == Role.ADMIN):
        raise PermissionDenied("Only administrators can manage accounts.")


def _block_protected(actor, target, verb: str, past: str):
    """Own account and any ADMIN account are protected from destructive actions."""
    if actor.pk == target.pk:
        raise UserActionError(f"You cannot {verb} your own account.")
    if target.role == Role.ADMIN:
        raise UserActionError(f"Administrator accounts cannot be {past}.")


def approve_user(actor, target):
    _require_admin(actor)
    if target.approval_status == ApprovalStatus.APPROVED:
        raise UserActionError(f"{target} is already approved.")
    target.approval_status = ApprovalStatus.APPROVED
    target.save(update_fields=["approval_status"])
    return target


def reject_user(actor, target):
    _require_admin(actor)
    _block_protected(actor, target, "reject", "rejected")
    if target.approval_status == ApprovalStatus.REJECTED:
        raise UserActionError(f"{target} is already rejected.")
    target.approval_status = ApprovalStatus.REJECTED
    target.save(update_fields=["approval_status"])
    return target


def deactivate_user(actor, target):
    _require_admin(actor)
    _block_protected(actor, target, "deactivate", "deactivated")
    if not target.is_active:
        raise UserActionError(f"{target} is already deactivated.")
    target.is_active = False
    target.save(update_fields=["is_active"])
    return target


def reactivate_user(actor, target):
    _require_admin(actor)
    if target.is_active:
        raise UserActionError(f"{target} is already active.")
    target.is_active = True
    target.save(update_fields=["is_active"])
    return target


def update_user(actor, target, *, full_name=None, role=None, approval_status=None):
    """Edit full_name / role / approval_status. None means 'leave unchanged'."""
    _require_admin(actor)
    protected = actor.pk == target.pk or target.role == Role.ADMIN
    role_changes = role is not None and role != target.role
    status_changes = approval_status is not None and approval_status != target.approval_status

    if protected and role_changes:
        raise UserActionError(
            "You cannot change the role of your own account or of an administrator."
        )
    if protected and status_changes:
        raise UserActionError(
            "You cannot change the approval status of your own account or of an administrator."
        )
    if role_changes and role not in EDITABLE_ROLES:
        raise UserActionError("Role must be Teacher or Parent.")
    if status_changes and approval_status not in ApprovalStatus.values:
        raise UserActionError("Unknown approval status.")

    if full_name is not None:
        target.full_name = full_name.strip()
    if role_changes:
        target.role = role
    if status_changes:
        target.approval_status = approval_status
    target.save()
    return target


def get_approval_followup(user) -> str | None:
    """Extra message to show the admin after approving this user, if any."""
    return PARENT_LINK_REMINDER if user.role == Role.PARENT else None

def get_teacher_dashboard(teacher):
    from django.utils import timezone

    from assignments.models import DailyAssignment
    from children.models import Child, Classroom
    from evaluations.models import Evaluation

    classrooms = Classroom.objects.filter(teacher=teacher)
    children = Child.objects.filter(classroom__teacher=teacher)
    pending = DailyAssignment.objects.filter(
        child__classroom__teacher=teacher,
        date__lte=timezone.localdate(),
        evaluation__isnull=True,
    )
    recent = (
        Evaluation.objects.filter(assignment__child__classroom__teacher=teacher)
        .select_related("assignment__child", "assignment__activity")
        .order_by("-evaluated_at")[:5]
    )
    return {
        "classroom_count": classrooms.count(),
        "child_count": children.count(),
        "pending_evaluations": pending.count(),
        "recent_evaluations": list(recent),
    }