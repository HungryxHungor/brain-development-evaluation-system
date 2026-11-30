from django.conf import settings
from django.db import models


class AgeGroup(models.IntegerChoices):
    THREE = 3, "3 years"
    FOUR = 4, "4 years"
    FIVE = 5, "5 years"


class Classroom(models.Model):
    name = models.CharField(max_length=100)
    age_group = models.PositiveSmallIntegerField(choices=AgeGroup.choices)
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="classrooms",
        limit_choices_to={"role": "TEACHER"},
    )

    def __str__(self):
        return f"{self.name} (age {self.age_group})"


class Child(models.Model):
    full_name = models.CharField(max_length=150)
    date_of_birth = models.DateField()
    classroom = models.ForeignKey(Classroom, on_delete=models.PROTECT, related_name="children")
    parent = models.ForeignKey(  # nullable: linked after the parent is approved
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="children",
        limit_choices_to={"role": "PARENT"},
    )

    class Meta:
        verbose_name_plural = "children"

    def __str__(self):
        return self.full_name