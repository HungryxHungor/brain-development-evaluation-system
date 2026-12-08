from datetime import date
from io import StringIO
from unittest.mock import patch

from django.core.management import CommandError, call_command
from django.test import TestCase
from django.utils import timezone

from accounts.models import ApprovalStatus, Role, User
from activities.models import Activity, ActivityCategory
from children.models import Child, Classroom

from .management.commands.seed_demo import DEMO_PASSWORD

CALL_COMMAND_PATH = "dashboard_admin.management.commands.seed_demo.call_command"


def age_on(dob, today):
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


class SeedDemoTests(TestCase):
    def run_seed(self, *args, fixture_error=None):
        out = StringIO()
        with patch(CALL_COMMAND_PATH, side_effect=fixture_error) as mocked:
            call_command("seed_demo", *args, stdout=out)
        return out.getvalue(), mocked

    def demo_counts(self):
        return (
            User.objects.filter(username__startswith="demo_").count(),
            Classroom.objects.filter(name__startswith="Demo ").count(),
            Child.objects.filter(classroom__teacher__username__startswith="demo_").count(),
        )

    def test_run_twice_creates_no_duplicates(self):
        self.run_seed()
        self.assertEqual(self.demo_counts(), (9, 3, 6))
        self.run_seed()
        self.assertEqual(self.demo_counts(), (9, 3, 6))
        self.assertEqual(Child.objects.count(), 6)

    def test_roles_and_statuses(self):
        self.run_seed()
        demo = User.objects.filter(username__startswith="demo_")
        self.assertEqual(demo.filter(role=Role.ADMIN, approval_status=ApprovalStatus.APPROVED).count(), 1)
        self.assertEqual(demo.filter(role=Role.TEACHER, approval_status=ApprovalStatus.APPROVED).count(), 2)
        self.assertEqual(demo.filter(role=Role.PARENT, approval_status=ApprovalStatus.APPROVED).count(), 4)
        self.assertEqual(demo.filter(approval_status=ApprovalStatus.PENDING).count(), 2)
        self.assertTrue(User.objects.get(username="demo_parent1").check_password(DEMO_PASSWORD))

    def test_classrooms_children_and_ages(self):
        self.run_seed()
        self.assertEqual(
            sorted(Classroom.objects.values_list("age_group", flat=True)), [3, 4, 5]
        )
        self.assertEqual(
            set(Classroom.objects.values_list("teacher__username", flat=True)),
            {"demo_teacher1", "demo_teacher2"},
        )
        today = timezone.localdate()
        for child in Child.objects.select_related("classroom", "parent"):
            self.assertEqual(age_on(child.date_of_birth, today), child.classroom.age_group)
            self.assertTrue(child.parent.username.startswith("demo_parent"))
            self.assertEqual(child.parent.approval_status, ApprovalStatus.APPROVED)
        self.assertEqual(User.objects.get(username="demo_parent1").children.count(), 2)

    def test_pending_users_have_no_children(self):
        self.run_seed()
        self.assertEqual(Child.objects.filter(parent__username="demo_parent_pending").count(), 0)

    def test_fixture_is_requested(self):
        _, mocked = self.run_seed()
        mocked.assert_called_once_with("loaddata", "library", verbosity=0)

    def test_missing_fixture_warns_but_does_not_fail(self):
        output, _ = self.run_seed(fixture_error=CommandError("No fixture named 'library' found."))
        self.assertIn("Could not load fixture", output)
        self.assertEqual(self.demo_counts(), (9, 3, 6))

    def test_output_lists_password_and_usernames(self):
        output, _ = self.run_seed()
        self.assertIn(DEMO_PASSWORD, output)
        for username in ("demo_admin", "demo_teacher1", "demo_parent_pending"):
            self.assertIn(username, output)


class SeedDemoResetTests(TestCase):
    def run_seed(self, *args):
        with patch(CALL_COMMAND_PATH):
            call_command("seed_demo", *args, stdout=StringIO())

    def make_real_data(self):
        teacher = User.objects.create_user(
            "real_teacher", password="pw12345!", role=Role.TEACHER,
            approval_status=ApprovalStatus.APPROVED,
        )
        parent = User.objects.create_user(
            "real_parent", password="pw12345!", role=Role.PARENT,
            approval_status=ApprovalStatus.APPROVED,
        )
        room = Classroom.objects.create(name="Real Room", age_group=4, teacher=teacher)
        Child.objects.create(
            full_name="Real Child", date_of_birth=date(2021, 5, 5), classroom=room, parent=parent
        )

    def test_reset_removes_only_demo_data(self):
        self.make_real_data()
        self.run_seed()
        demo_parent = User.objects.get(username="demo_parent1")
        demo_room = Classroom.objects.get(age_group=3)
        extra = Child.objects.create(
            full_name="Extra Demo Child", date_of_birth=date(2022, 1, 1),
            classroom=demo_room, parent=demo_parent,
        )

        self.run_seed("--reset")

        self.assertFalse(Child.objects.filter(pk=extra.pk).exists())
        # Real data untouched.
        self.assertTrue(User.objects.filter(username__in=["real_teacher", "real_parent"]).count() == 2)
        self.assertTrue(Classroom.objects.filter(name="Real Room").exists())
        self.assertTrue(Child.objects.filter(full_name="Real Child").exists())
        # Demo data is re-created cleanly.
        self.assertEqual(User.objects.filter(username__startswith="demo_").count(), 9)
        self.assertEqual(Classroom.objects.filter(name__startswith="Demo ").count(), 3)
        self.assertEqual(Child.objects.exclude(full_name="Real Child").count(), 6)

    def test_reset_on_empty_database_is_safe(self):
        self.run_seed("--reset")
        self.assertEqual(User.objects.filter(username__startswith="demo_").count(), 9)

    def test_reset_aborts_if_demo_user_owns_activities(self):
        self.run_seed()
        teacher = User.objects.get(username="demo_teacher1")
        category = ActivityCategory.objects.create(name="Motor")
        Activity.objects.create(
            title="Blocking", description="d", instructions="i", objective="o",
            category=category, age_group=3, est_minutes=5, created_by=teacher,
        )
        with self.assertRaises(CommandError):
            self.run_seed("--reset")
        # Nothing was deleted.
        self.assertEqual(User.objects.filter(username__startswith="demo_").count(), 9)
        self.assertEqual(Child.objects.count(), 6)