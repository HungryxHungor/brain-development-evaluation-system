from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("username", "full_name", "role", "approval_status", "is_staff")
    list_filter = ("role", "approval_status", "is_staff")
    search_fields = ("username", "full_name", "email")
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("Project fields", {"fields": ("full_name", "role", "approval_status", "registration_note")}),
    )
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (
        ("Project fields", {"fields": ("full_name", "email", "role", "approval_status")}),
    )