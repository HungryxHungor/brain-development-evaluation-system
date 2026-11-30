from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class Evaluation(models.Model):
    class CompletionStatus(models.TextChoices):
        COMPLETED = "COMPLETED", "Completed"
        PARTIAL = "PARTIAL", "Partial"
        NOT_COMPLETED = "NOT_COMPLETED", "Not completed"

    assignment = models.OneToOneField(
        "assignments.DailyAssignment", on_delete=models.CASCADE, related_name="evaluation"
    )
    score = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(10)]
    )
    time_taken_sec = models.PositiveIntegerField()
    attempts = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    completion_status = models.CharField(max_length=15, choices=CompletionStatus.choices)
    observations = models.TextField(blank=True)
    developmental_objective = models.TextField(blank=True)
    suggestions = models.TextField(blank=True)
    home_activity = models.TextField(blank=True)
    evaluated_at = models.DateTimeField(default=timezone.now)
    # Teacher-of-classroom-only create/edit is enforced in evaluations/services.py (later phase).

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(score__gte=0, score__lte=10), name="evaluation_score_0_10"
            ),
            models.CheckConstraint(condition=models.Q(attempts__gte=1), name="evaluation_attempts_gte_1"),
        ]

    def __str__(self):
        return f"Evaluation of {self.assignment} - {self.score}/10"