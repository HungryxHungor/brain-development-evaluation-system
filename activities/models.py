from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from children.models import AgeGroup


class ActivityCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        verbose_name_plural = "activity categories"

    def __str__(self):
        return self.name


class Activity(models.Model):
    class Difficulty(models.TextChoices):
        EASY = "EASY", "Easy"
        MEDIUM = "MEDIUM", "Medium"
        HARD = "HARD", "Hard"

    class SourceType(models.TextChoices):
        LIBRARY = "LIBRARY", "Library"
        TEACHER = "TEACHER", "Teacher"
        INTERNET = "INTERNET", "Internet"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REMOVED = "REMOVED", "Removed"

    title = models.CharField(max_length=200)
    description = models.TextField()
    instructions = models.TextField()
    materials = models.TextField(blank=True)
    objective = models.TextField()
    category = models.ForeignKey(ActivityCategory, on_delete=models.PROTECT, related_name="activities")
    age_group = models.PositiveSmallIntegerField(choices=AgeGroup.choices)
    difficulty = models.CharField(max_length=10, choices=Difficulty.choices, default=Difficulty.EASY)
    est_minutes = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    source_type = models.CharField(max_length=10, choices=SourceType.choices, default=SourceType.LIBRARY)
    reference_url = models.URLField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="created_activities"
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)

    class Meta:
        verbose_name_plural = "activities"

    def __str__(self):
        return f"{self.title} (age {self.age_group})"