from django.contrib import admin

from .models import Child, Classroom


@admin.register(Classroom)
class ClassroomAdmin(admin.ModelAdmin):
    list_display = ("name", "age_group", "teacher")
    list_filter = ("age_group",)
    search_fields = ("name", "teacher__username", "teacher__full_name")


@admin.register(Child)
class ChildAdmin(admin.ModelAdmin):
    list_display = ("full_name", "date_of_birth", "classroom", "parent")
    list_filter = ("classroom",)
    search_fields = ("full_name", "parent__username", "parent__full_name")