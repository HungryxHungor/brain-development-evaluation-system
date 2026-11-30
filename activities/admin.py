from django.contrib import admin

from .models import Activity, ActivityCategory


@admin.register(ActivityCategory)
class ActivityCategoryAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "age_group", "difficulty", "source_type", "status", "created_by")
    list_filter = ("status", "age_group", "category", "source_type", "difficulty")
    search_fields = ("title", "description")