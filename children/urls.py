from django.urls import path

from . import views

app_name = "children"

urlpatterns = [
    path("classrooms/", views.ClassroomListView.as_view(), name="classroom_list"),
    path("classrooms/new/", views.ClassroomCreateView.as_view(), name="classroom_create"),
    path("classrooms/<int:pk>/edit/", views.ClassroomUpdateView.as_view(), name="classroom_update"),
    path("", views.ChildListView.as_view(), name="child_list"),
    path("new/", views.ChildCreateView.as_view(), name="child_create"),
    path("<int:pk>/edit/", views.ChildUpdateView.as_view(), name="child_update"),
]