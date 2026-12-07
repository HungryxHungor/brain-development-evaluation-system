from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from accounts.models import Role

from .models import Evaluation


EVALUATION_FIELDS = (
    "score",
    "time_taken_sec",
    "attempts",
    "completion_status",
    "observations",
    "developmental_objective",
    "suggestions",
    "home_activity",
)


def submit_evaluation(*, teacher, assignment, data):
    if (
        not teacher.is_authenticated
        or teacher.role != Role.TEACHER
        or not teacher.is_approved
        or assignment.child.classroom.teacher_id != teacher.pk
    ):
        raise PermissionDenied("Only the child's classroom teacher can submit this evaluation.")

    defaults = {field: data[field] for field in EVALUATION_FIELDS}
    defaults["evaluated_at"] = timezone.now()
    with transaction.atomic():
        evaluation, _ = Evaluation.objects.update_or_create(
            assignment=assignment,
            defaults=defaults,
        )
    return evaluation
