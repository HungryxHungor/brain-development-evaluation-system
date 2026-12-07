from django.urls import path

from . import views

app_name = "evaluations"

urlpatterns = [
    path("", views.TeacherAssignmentListView.as_view(), name="today"),
    path("assignments/<int:pk>/evaluate/", views.EvaluationUpdateView.as_view(), name="evaluate"),
]
