from .models import ApprovalStatus, Role

DASHBOARD_URL_NAMES = {
    Role.ADMIN: "accounts:admin_dashboard",
    Role.TEACHER: "accounts:teacher_dashboard",
    Role.PARENT: "accounts:parent_dashboard",
}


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