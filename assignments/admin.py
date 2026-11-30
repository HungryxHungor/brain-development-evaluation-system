from django.contrib import admin

from .models import DailyAssignment


@admin.register(DailyAssignment)
class DailyAssignmentAdmin(admin.ModelAdmin):
    list_display = ("child", "activity", "date", "assigned_by")
    list_filter = ("date",)
    date_hierarchy = "date"
    search_fields = ("child__full_name", "activity__title")