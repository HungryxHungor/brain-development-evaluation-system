from django.urls import path

from . import views

app_name = "activities"

urlpatterns = [
    path("", views.ActivityLibraryView.as_view(), name="list"),
    path("<int:pk>/", views.ActivityDetailView.as_view(), name="detail"),
    path("manage/", views.AdminActivityListView.as_view(), name="admin_list"),
    path("manage/new/", views.AdminActivityCreateView.as_view(), name="create"),
    path("manage/<int:pk>/edit/", views.AdminActivityUpdateView.as_view(), name="edit"),
]