from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class Role(models.TextChoices):
    ADMIN = "ADMIN", "Admin"
    TEACHER = "TEACHER", "Teacher"
    PARENT = "PARENT", "Parent"


class ApprovalStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"


class CustomUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields["role"] = Role.ADMIN
        extra_fields["approval_status"] = ApprovalStatus.APPROVED
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.PARENT)
    full_name = models.CharField(max_length=150, blank=True)
    approval_status = models.CharField(
        max_length=10, choices=ApprovalStatus.choices, default=ApprovalStatus.PENDING
    )
    registration_note = models.TextField(blank=True)

    objects = CustomUserManager()

    @property
    def is_approved(self) -> bool:
        return self.approval_status == ApprovalStatus.APPROVED

    def save(self, *args, **kwargs):
        # Superusers (createsuperuser or the is_superuser checkbox in admin) are always ADMIN + APPROVED.
        if self.is_superuser:
            self.role = Role.ADMIN
            self.approval_status = ApprovalStatus.APPROVED
        super().save(*args, **kwargs)

    def __str__(self):
        return self.full_name or self.username