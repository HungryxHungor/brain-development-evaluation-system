from django.urls import path

from . import views

app_name = "activities"

urlpatterns = [
    path("", views.ActivityLibraryView.as_view(), name="list"),

    # Teacher "my activities"
    path("my/", views.MyActivityListView.as_view(), name="my_list"),
    path("my/new/", views.MyActivityCreateView.as_view(), name="my_create"),
    path("my/<int:pk>/edit/", views.MyActivityUpdateView.as_view(), name="my_edit"),

    path("<int:pk>/", views.ActivityDetailView.as_view(), name="detail"),
    path("manage/", views.AdminActivityListView.as_view(), name="admin_list"),
    path("manage/new/", views.AdminActivityCreateView.as_view(), name="create"),
    path("manage/<int:pk>/edit/", views.AdminActivityUpdateView.as_view(), name="edit"),
]
