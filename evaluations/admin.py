from django.contrib import admin

from .models import Evaluation


@admin.register(Evaluation)
class EvaluationAdmin(admin.ModelAdmin):
    list_display = ("assignment", "score", "completion_status", "attempts", "evaluated_at")
    list_filter = ("completion_status",)
    search_fields = ("assignment__child__full_name", "assignment__activity__title")