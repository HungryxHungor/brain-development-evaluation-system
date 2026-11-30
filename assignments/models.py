from django.conf import settings
from django.db import models


class DailyAssignment(models.Model):
    child = models.ForeignKey("children.Child", on_delete=models.CASCADE, related_name="assignments")
    activity = models.ForeignKey("activities.Activity", on_delete=models.PROTECT, related_name="assignments")
    date = models.DateField()
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="given_assignments"
    )
    # Max 3 per child per day and the age rule are enforced in assignments/services.py (later phase).

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["child", "activity", "date"], name="unique_child_activity_date"
            )
        ]

    def __str__(self):
        return f"{self.child} - {self.activity.title} ({self.date})"