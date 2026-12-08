from django.urls import path

from . import views

app_name = "dashboard_admin"

urlpatterns = [
    path("", views.DashboardHomeView.as_view(), name="home"),
    # accounts
    path("approvals/", views.ApprovalQueueView.as_view(), name="approval_queue"),
    path("users/", views.UserListView.as_view(), name="user_list"),
    path("users/<int:pk>/edit/", views.UserUpdateView.as_view(), name="user_edit"),
    path("users/<int:pk>/approve/", views.UserApproveView.as_view(), name="user_approve"),
    path("users/<int:pk>/reject/", views.UserRejectView.as_view(), name="user_reject"),
    path("users/<int:pk>/deactivate/", views.UserDeactivateView.as_view(), name="user_deactivate"),
    path("users/<int:pk>/reactivate/", views.UserReactivateView.as_view(), name="user_reactivate"),
    # categories
    path("categories/", views.CategoryListView.as_view(), name="category_list"),
    path("categories/new/", views.CategoryCreateView.as_view(), name="category_create"),
    path("categories/<int:pk>/rename/", views.CategoryRenameView.as_view(), name="category_rename"),
    path("categories/<int:pk>/delete/", views.CategoryDeleteView.as_view(), name="category_delete"),
    # activity moderation
    path("moderation/", views.ModerationQueueView.as_view(), name="moderation_queue"),
    path("activities/", views.AdminActivityListView.as_view(), name="activity_list"),
    path("activities/<int:pk>/", views.AdminActivityDetailView.as_view(), name="activity_detail"),
    path("activities/<int:pk>/approve/", views.ActivityApproveView.as_view(), name="activity_approve"),
    path("activities/<int:pk>/reject/", views.ActivityRejectView.as_view(), name="activity_reject"),
    path("activities/<int:pk>/remove/", views.ActivityRemoveView.as_view(), name="activity_remove"),
    path("activities/<int:pk>/restore/", views.ActivityRestoreView.as_view(), name="activity_restore"),
    #statistics
    path("statistics/", views.StatisticsView.as_view(), name="statistics"),
    path("statistics/export/", views.StatisticsExportView.as_view(), name="statistics_export"),
]