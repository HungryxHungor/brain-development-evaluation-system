from datetime import date

from django.core.exceptions import PermissionDenied
from django.test import Client, TestCase
from django.urls import reverse

from accounts import services as account_services
from accounts.models import ApprovalStatus, Role, User
from accounts.services import UserActionError
from activities.models import Activity, ActivityCategory
from children.models import Child, Classroom

PASSWORD = "Testpass#2026"


def make_user(username, role, status=ApprovalStatus.APPROVED, **extra):
    extra.setdefault("full_name", username.replace("_", " ").title())
    return User.objects.create_user(
        username=username, password=PASSWORD, role=role, approval_status=status, **extra
    )


class AdminTestBase(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin1", "admin1@example.com", PASSWORD)
        self.other_admin = User.objects.create_superuser("admin2", "admin2@example.com", PASSWORD)
        self.teacher = make_user("teacher1", Role.TEACHER)
        self.parent = make_user("parent1", Role.PARENT)
        self.pending_teacher = make_user("pending_teacher", Role.TEACHER, ApprovalStatus.PENDING)
        self.pending_parent = make_user(
            "pending_parent", Role.PARENT, ApprovalStatus.PENDING,
            registration_note="Parent of Rahim Khan",
        )


# ------------------------------------------------------------------ service rules

class ApproveUserTests(AdminTestBase):
    def test_approves_pending_user(self):
        account_services.approve_user(self.admin, self.pending_parent)
        self.pending_parent.refresh_from_db()
        self.assertEqual(self.pending_parent.approval_status, ApprovalStatus.APPROVED)

    def test_rejected_user_can_be_approved(self):
        self.pending_parent.approval_status = ApprovalStatus.REJECTED
        self.pending_parent.save()
        account_services.approve_user(self.admin, self.pending_parent)
        self.pending_parent.refresh_from_db()
        self.assertEqual(self.pending_parent.approval_status, ApprovalStatus.APPROVED)

    def test_already_approved_is_an_error(self):
        with self.assertRaisesMessage(UserActionError, "already approved"):
            account_services.approve_user(self.admin, self.teacher)

    def test_non_admin_actor_is_refused(self):
        with self.assertRaises(PermissionDenied):
            account_services.approve_user(self.teacher, self.pending_parent)


class RejectUserTests(AdminTestBase):
    def test_rejects_pending_user(self):
        account_services.reject_user(self.admin, self.pending_teacher)
        self.pending_teacher.refresh_from_db()
        self.assertEqual(self.pending_teacher.approval_status, ApprovalStatus.REJECTED)

    def test_cannot_reject_own_account(self):
        with self.assertRaisesMessage(UserActionError, "your own account"):
            account_services.reject_user(self.admin, self.admin)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.approval_status, ApprovalStatus.APPROVED)

    def test_cannot_reject_another_admin(self):
        with self.assertRaisesMessage(UserActionError, "Administrator accounts"):
            account_services.reject_user(self.admin, self.other_admin)
        self.other_admin.refresh_from_db()
        self.assertEqual(self.other_admin.approval_status, ApprovalStatus.APPROVED)

    def test_already_rejected_is_an_error(self):
        account_services.reject_user(self.admin, self.pending_teacher)
        with self.assertRaisesMessage(UserActionError, "already rejected"):
            account_services.reject_user(self.admin, self.pending_teacher)


class DeactivateUserTests(AdminTestBase):
    def test_deactivates_user(self):
        account_services.deactivate_user(self.admin, self.teacher)
        self.teacher.refresh_from_db()
        self.assertFalse(self.teacher.is_active)

    def test_cannot_deactivate_own_account(self):
        with self.assertRaisesMessage(UserActionError, "your own account"):
            account_services.deactivate_user(self.admin, self.admin)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_cannot_deactivate_another_admin(self):
        with self.assertRaisesMessage(UserActionError, "Administrator accounts"):
            account_services.deactivate_user(self.admin, self.other_admin)
        self.other_admin.refresh_from_db()
        self.assertTrue(self.other_admin.is_active)

    def test_already_deactivated_is_an_error(self):
        account_services.deactivate_user(self.admin, self.teacher)
        with self.assertRaisesMessage(UserActionError, "already deactivated"):
            account_services.deactivate_user(self.admin, self.teacher)


class ReactivateUserTests(AdminTestBase):
    def test_reactivates_user(self):
        self.teacher.is_active = False
        self.teacher.save()
        account_services.reactivate_user(self.admin, self.teacher)
        self.teacher.refresh_from_db()
        self.assertTrue(self.teacher.is_active)

    def test_already_active_is_an_error(self):
        with self.assertRaisesMessage(UserActionError, "already active"):
            account_services.reactivate_user(self.admin, self.teacher)


class UpdateUserTests(AdminTestBase):
    def test_updates_name_role_and_status(self):
        account_services.update_user(
            self.admin, self.teacher,
            full_name="  New Name ", role=Role.PARENT, approval_status=ApprovalStatus.REJECTED,
        )
        self.teacher.refresh_from_db()
        self.assertEqual(self.teacher.full_name, "New Name")
        self.assertEqual(self.teacher.role, Role.PARENT)
        self.assertEqual(self.teacher.approval_status, ApprovalStatus.REJECTED)

    def test_none_leaves_fields_unchanged(self):
        account_services.update_user(self.admin, self.teacher, full_name="Only Name")
        self.teacher.refresh_from_db()
        self.assertEqual(self.teacher.role, Role.TEACHER)
        self.assertEqual(self.teacher.approval_status, ApprovalStatus.APPROVED)

    def test_cannot_change_own_role(self):
        with self.assertRaisesMessage(UserActionError, "change the role"):
            account_services.update_user(self.admin, self.admin, role=Role.TEACHER)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, Role.ADMIN)

    def test_cannot_change_role_of_another_admin(self):
        with self.assertRaisesMessage(UserActionError, "change the role"):
            account_services.update_user(self.admin, self.other_admin, role=Role.PARENT)
        self.other_admin.refresh_from_db()
        self.assertEqual(self.other_admin.role, Role.ADMIN)

    def test_cannot_change_approval_status_of_an_admin(self):
        with self.assertRaisesMessage(UserActionError, "change the approval status"):
            account_services.update_user(
                self.admin, self.other_admin, approval_status=ApprovalStatus.PENDING
            )
        self.other_admin.refresh_from_db()
        self.assertEqual(self.other_admin.approval_status, ApprovalStatus.APPROVED)

    def test_admin_can_edit_own_full_name(self):
        account_services.update_user(self.admin, self.admin, full_name="Boss")
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.full_name, "Boss")
        self.assertEqual(self.admin.role, Role.ADMIN)

    def test_role_must_be_teacher_or_parent(self):
        with self.assertRaisesMessage(UserActionError, "Teacher or Parent"):
            account_services.update_user(self.admin, self.parent, role=Role.ADMIN)
        self.parent.refresh_from_db()
        self.assertEqual(self.parent.role, Role.PARENT)

    def test_unknown_approval_status_is_an_error(self):
        with self.assertRaisesMessage(UserActionError, "Unknown approval status"):
            account_services.update_user(self.admin, self.parent, approval_status="BANNED")

    def test_non_admin_actor_is_refused(self):
        with self.assertRaises(PermissionDenied):
            account_services.update_user(self.teacher, self.parent, full_name="X")


# ------------------------------------------------------------------ role access

class RoleAccessTests(AdminTestBase):
    def get_urls(self):
        return [
            reverse("dashboard_admin:home"),
            reverse("dashboard_admin:approval_queue"),
            reverse("dashboard_admin:user_list"),
            reverse("dashboard_admin:user_edit", args=[self.pending_parent.pk]),
        ]

    def post_urls(self):
        return [
            reverse(f"dashboard_admin:{name}", args=[self.pending_parent.pk])
            for name in ("user_approve", "user_reject", "user_deactivate", "user_reactivate")
        ]

    def assert_target_untouched(self):
        self.pending_parent.refresh_from_db()
        self.assertEqual(self.pending_parent.approval_status, ApprovalStatus.PENDING)
        self.assertTrue(self.pending_parent.is_active)

    def test_anonymous_is_redirected_to_login(self):
        login_url = reverse("accounts:login")
        for url in self.get_urls():
            with self.subTest(method="GET", url=url):
                response = self.client.get(url)
                self.assertRedirects(
                    response, f"{login_url}?next={url}", fetch_redirect_response=False
                )
        for url in self.post_urls():
            with self.subTest(method="POST", url=url):
                response = self.client.post(url)
                self.assertRedirects(
                    response, f"{login_url}?next={url}", fetch_redirect_response=False
                )
        self.assert_target_untouched()

    def _assert_forbidden_for(self, user):
        self.client.force_login(user)
        for url in self.get_urls():
            with self.subTest(method="GET", url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
        for url in self.post_urls():
            with self.subTest(method="POST", url=url):
                self.assertEqual(self.client.post(url).status_code, 403)
        self.assert_target_untouched()

    def test_teacher_gets_403(self):
        self._assert_forbidden_for(self.teacher)

    def test_parent_gets_403(self):
        self._assert_forbidden_for(self.parent)

    def test_admin_can_open_pages(self):
        self.client.force_login(self.admin)
        for url in self.get_urls():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_action_urls_reject_get_for_admin(self):
        self.client.force_login(self.admin)
        for url in self.post_urls():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 405)

    def test_post_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        response = client.post(reverse("dashboard_admin:user_approve", args=[self.pending_parent.pk]))
        self.assertEqual(response.status_code, 403)
        self.assert_target_untouched()


# ------------------------------------------------------------------ dashboard home

class DashboardHomeTests(AdminTestBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def test_url_path_is_unchanged(self):
        self.assertEqual(reverse("dashboard_admin:home"), "/dashboard/admin/")

    def test_counts_with_data(self):
        classroom = Classroom.objects.create(name="Sunflowers", age_group=4, teacher=self.teacher)
        Child.objects.create(
            full_name="Rahim Khan", date_of_birth=date(2022, 5, 1), classroom=classroom
        )
        category = ActivityCategory.objects.create(name="Motor skills")
        for index, status in enumerate(
            [Activity.Status.PENDING, Activity.Status.PENDING, Activity.Status.APPROVED]
        ):
            Activity.objects.create(
                title=f"Activity {index}", description="d", instructions="i", objective="o",
                category=category, age_group=4, est_minutes=10,
                created_by=self.teacher, status=status,
            )
        response = self.client.get(reverse("dashboard_admin:home"))
        self.assertEqual(
            response.context["counts"],
            {
                "pending_registrations": 2,
                "approved_teachers": 1,
                "approved_parents": 1,
                "total_children": 1,
                "pending_activities": 2,
            },
        )

    def test_admin_login_lands_on_dashboard(self):
        self.client.logout()
        response = self.client.post(
            reverse("accounts:login"), {"username": "admin1", "password": PASSWORD}
        )
        self.assertRedirects(response, reverse("dashboard_admin:home"))


class EmptyDashboardTests(TestCase):
    def test_counts_are_zero_when_tables_are_empty(self):
        admin = User.objects.create_superuser("solo", "solo@example.com", PASSWORD)
        self.client.force_login(admin)
        response = self.client.get(reverse("dashboard_admin:home"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context["counts"].values()), {0})


# ------------------------------------------------------------------ approval queue

class ApprovalQueueTests(AdminTestBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.queue_url = reverse("dashboard_admin:approval_queue")

    def test_lists_only_pending_users(self):
        response = self.client.get(self.queue_url)
        self.assertEqual(
            set(response.context["pending_users"]), {self.pending_teacher, self.pending_parent}
        )

    def test_shows_note_and_username(self):
        response = self.client.get(self.queue_url)
        self.assertContains(response, "Parent of Rahim Khan")
        self.assertContains(response, "pending_parent")

    def test_filter_by_role(self):
        response = self.client.get(self.queue_url, {"role": "PARENT"})
        self.assertEqual(set(response.context["pending_users"]), {self.pending_parent})
        response = self.client.get(self.queue_url, {"role": "TEACHER"})
        self.assertEqual(set(response.context["pending_users"]), {self.pending_teacher})

    def test_invalid_role_filter_is_ignored(self):
        response = self.client.get(self.queue_url, {"role": "ADMIN"})
        self.assertEqual(
            set(response.context["pending_users"]), {self.pending_teacher, self.pending_parent}
        )

    def test_approve_parent_shows_link_reminder(self):
        response = self.client.post(
            reverse("dashboard_admin:user_approve", args=[self.pending_parent.pk]),
            {"next": self.queue_url},
            follow=True,
        )
        self.pending_parent.refresh_from_db()
        self.assertEqual(self.pending_parent.approval_status, ApprovalStatus.APPROVED)
        self.assertEqual(response.redirect_chain[-1][0], self.queue_url)
        self.assertContains(response, "link this parent")

    def test_approve_teacher_has_no_parent_reminder(self):
        response = self.client.post(
            reverse("dashboard_admin:user_approve", args=[self.pending_teacher.pk]),
            {"next": self.queue_url},
            follow=True,
        )
        self.pending_teacher.refresh_from_db()
        self.assertEqual(self.pending_teacher.approval_status, ApprovalStatus.APPROVED)
        self.assertNotContains(response, "link this parent")

    def test_reject_pending_user(self):
        self.client.post(
            reverse("dashboard_admin:user_reject", args=[self.pending_teacher.pk]),
            {"next": self.queue_url},
        )
        self.pending_teacher.refresh_from_db()
        self.assertEqual(self.pending_teacher.approval_status, ApprovalStatus.REJECTED)

    def test_unsafe_next_url_is_ignored(self):
        response = self.client.post(
            reverse("dashboard_admin:user_approve", args=[self.pending_teacher.pk]),
            {"next": "https://evil.example/"},
        )
        self.assertRedirects(
            response, reverse("dashboard_admin:user_list"), fetch_redirect_response=False
        )


# ------------------------------------------------------------------ user list

class UserListTests(AdminTestBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.list_url = reverse("dashboard_admin:user_list")

    def listed(self, **params):
        response = self.client.get(self.list_url, params)
        return set(response.context["managed_users"])

    def test_search_by_username(self):
        self.assertEqual(self.listed(q="teacher1"), {self.teacher})

    def test_search_by_full_name(self):
        self.assertEqual(self.listed(q="pending par"), {self.pending_parent})

    def test_filter_by_role(self):
        self.assertEqual(self.listed(role="TEACHER"), {self.teacher, self.pending_teacher})

    def test_filter_by_approval_status(self):
        self.assertEqual(
            self.listed(approval_status="PENDING"), {self.pending_teacher, self.pending_parent}
        )

    def test_combined_filters(self):
        self.assertEqual(self.listed(role="PARENT", approval_status="APPROVED"), {self.parent})

    def test_no_reject_or_deactivate_buttons_for_admin_accounts(self):
        response = self.client.get(self.list_url)
        for admin in (self.admin, self.other_admin):
            for name in ("user_reject", "user_deactivate"):
                self.assertNotContains(response, reverse(f"dashboard_admin:{name}", args=[admin.pk]))
        self.assertContains(
            response, reverse("dashboard_admin:user_deactivate", args=[self.teacher.pk])
        )

    def test_deactivate_and_reactivate_via_post(self):
        self.client.post(reverse("dashboard_admin:user_deactivate", args=[self.teacher.pk]))
        self.teacher.refresh_from_db()
        self.assertFalse(self.teacher.is_active)
        self.client.post(reverse("dashboard_admin:user_reactivate", args=[self.teacher.pk]))
        self.teacher.refresh_from_db()
        self.assertTrue(self.teacher.is_active)

    def test_reject_approved_user_via_post(self):
        self.client.post(reverse("dashboard_admin:user_reject", args=[self.parent.pk]))
        self.parent.refresh_from_db()
        self.assertEqual(self.parent.approval_status, ApprovalStatus.REJECTED)

    def test_self_deactivation_is_blocked_with_message(self):
        response = self.client.post(
            reverse("dashboard_admin:user_deactivate", args=[self.admin.pk]), follow=True
        )
        self.assertContains(response, "cannot deactivate your own account")
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_other_admin_deactivation_is_blocked_with_message(self):
        response = self.client.post(
            reverse("dashboard_admin:user_deactivate", args=[self.other_admin.pk]), follow=True
        )
        self.assertContains(response, "Administrator accounts cannot be deactivated")
        self.other_admin.refresh_from_db()
        self.assertTrue(self.other_admin.is_active)


# ------------------------------------------------------------------ user edit

class UserEditTests(AdminTestBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def edit_url(self, user):
        return reverse("dashboard_admin:user_edit", args=[user.pk])

    def test_edit_updates_fields(self):
        response = self.client.post(
            self.edit_url(self.teacher),
            {"full_name": "Teacher Renamed", "role": "PARENT", "approval_status": "APPROVED"},
        )
        self.assertRedirects(
            response, reverse("dashboard_admin:user_list"), fetch_redirect_response=False
        )
        self.teacher.refresh_from_db()
        self.assertEqual(self.teacher.full_name, "Teacher Renamed")
        self.assertEqual(self.teacher.role, Role.PARENT)

    def test_role_admin_is_rejected_by_form(self):
        response = self.client.post(
            self.edit_url(self.parent),
            {"full_name": "Parent One", "role": "ADMIN", "approval_status": "APPROVED"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("role", response.context["form"].errors)
        self.parent.refresh_from_db()
        self.assertEqual(self.parent.role, Role.PARENT)

    def test_admin_target_only_allows_full_name(self):
        url = self.edit_url(self.other_admin)
        response = self.client.get(url)
        self.assertNotIn("role", response.context["form"].fields)
        self.assertNotIn("approval_status", response.context["form"].fields)
        response = self.client.post(
            url, {"full_name": "Second Admin", "role": "PARENT", "approval_status": "REJECTED"}
        )
        self.assertEqual(response.status_code, 302)
        self.other_admin.refresh_from_db()
        self.assertEqual(self.other_admin.full_name, "Second Admin")
        self.assertEqual(self.other_admin.role, Role.ADMIN)
        self.assertEqual(self.other_admin.approval_status, ApprovalStatus.APPROVED)

    def test_own_account_only_allows_full_name(self):
        url = self.edit_url(self.admin)
        self.client.post(
            url, {"full_name": "Boss", "role": "TEACHER", "approval_status": "PENDING"}
        )
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.full_name, "Boss")
        self.assertEqual(self.admin.role, Role.ADMIN)
        self.assertEqual(self.admin.approval_status, ApprovalStatus.APPROVED)

    def test_approving_parent_via_edit_shows_reminder(self):
        response = self.client.post(
            self.edit_url(self.pending_parent),
            {"full_name": "Pending Parent", "role": "PARENT", "approval_status": "APPROVED"},
            follow=True,
        )
        self.pending_parent.refresh_from_db()
        self.assertEqual(self.pending_parent.approval_status, ApprovalStatus.APPROVED)
        self.assertContains(response, "link this parent")