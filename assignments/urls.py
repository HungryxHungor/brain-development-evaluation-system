from django.urls import path

from . import views

app_name = "assignments"

urlpatterns = [
    path("assign/", views.AssignmentCreateView.as_view(), name="assign"),
    path("child/<int:child_id>/", views.ChildDayAssignmentsView.as_view(), name="child_day"),
    path("<int:pk>/delete/", views.AssignmentDeleteView.as_view(), name="delete"),
]
