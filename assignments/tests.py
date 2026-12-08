# Create your tests here.
from datetime import date, timedelta
from datetime import date as _date
from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from unittest import skipUnless

from activities.models import Activity, ActivityCategory
from children.models import Child, Classroom

from .models import DailyAssignment
from .services import (
    assign_activities,
    assign_activity,
    delete_assignment,
    get_assignments_for_child,
)

User = get_user_model()
DAY = date(2026, 12, 8)


def make_user(username, role):
    return User.objects.create_user(
        username=username,
        password="pw12345!",
        role=role,
        full_name=username,
        approval_status="APPROVED",
    )


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("admin1", "ADMIN")
        cls.teacher = make_user("teacher1", "TEACHER")
        cls.teacher2 = make_user("teacher2", "TEACHER")
        cls.parent = make_user("parent1", "PARENT")
        cls.category = ActivityCategory.objects.create(name="Motor")
        cls.room = Classroom.objects.create(name="Sun", age_group=4, teacher=cls.teacher)
        cls.room2 = Classroom.objects.create(name="Moon", age_group=4, teacher=cls.teacher2)
        cls.child = Child.objects.create(
            full_name="Ali", date_of_birth=date(2022, 3, 1), classroom=cls.room, parent=cls.parent
        )
        cls.other_child = Child.objects.create(
            full_name="Bina", date_of_birth=date(2022, 4, 1), classroom=cls.room2, parent=cls.parent
        )

    def make_activity(self, title, age_group=4, status="APPROVED", created_by=None):
        return Activity.objects.create(
            title=title,
            description="d",
            instructions="i",
            materials="m",
            objective="o",
            category=self.category,
            age_group=age_group,
            difficulty="EASY",
            est_minutes=10,
            source_type="LIBRARY",
            created_by=created_by or self.admin,
            status=status,
        )

    def setUp(self):
        self.a1 = self.make_activity("Act1")
        self.a2 = self.make_activity("Act2")
        self.a3 = self.make_activity("Act3")
        self.a4 = self.make_activity("Act4")


class RoleAccessTests(Base):
    def urls(self):
        asg = DailyAssignment.objects.create(
            child=self.child, activity=self.a1, date=DAY, assigned_by=self.teacher
        )
        return [
            reverse("assignments:assign"),
            reverse("assignments:child_day", args=[self.child.pk]),
            reverse("assignments:delete", args=[asg.pk]),
        ]

    def test_anonymous_redirected_to_login(self):
        for url in self.urls():
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, url)
            self.assertIn("login", resp.url)

    def test_parent_forbidden(self):
        self.client.force_login(self.parent)
        for url in self.urls():
            self.assertIn(self.client.get(url).status_code, (302, 403), url)

    def test_admin_forbidden(self):
        self.client.force_login(self.admin)
        for url in self.urls():
            self.assertIn(self.client.get(url).status_code, (302, 403), url)

    def test_teacher_allowed(self):
        self.client.force_login(self.teacher)
        for url in self.urls():
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_teacher_cannot_view_other_classroom_child(self):
        self.client.force_login(self.teacher)
        resp = self.client.get(reverse("assignments:child_day", args=[self.other_child.pk]))
        self.assertEqual(resp.status_code, 404)

    def test_teacher_cannot_delete_other_teachers_assignment(self):
        asg = DailyAssignment.objects.create(
            child=self.other_child, activity=self.a1, date=DAY, assigned_by=self.teacher2
        )
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(reverse("assignments:delete", args=[asg.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("assignments:delete", args=[asg.pk])).status_code, 404)
        self.assertTrue(DailyAssignment.objects.filter(pk=asg.pk).exists())


class ServiceRuleTests(Base):
    def test_age_rule(self):
        wrong = self.make_activity("Wrong", age_group=5)
        with self.assertRaisesMessage(ValidationError, "age group"):
            assign_activity(self.child, wrong, DAY, self.teacher)
        self.assertEqual(DailyAssignment.objects.count(), 0)

    def test_max_three_per_day(self):
        for a in (self.a1, self.a2, self.a3):
            assign_activity(self.child, a, DAY, self.teacher)
        with self.assertRaisesMessage(ValidationError, "maximum is 3"):
            assign_activity(self.child, self.a4, DAY, self.teacher)
        # a different day is fine
        assign_activity(self.child, self.a4, DAY + timedelta(days=1), self.teacher)

    def test_unique_child_activity_date(self):
        assign_activity(self.child, self.a1, DAY, self.teacher)
        with self.assertRaisesMessage(ValidationError, "already assigned"):
            assign_activity(self.child, self.a1, DAY, self.teacher)
        self.assertEqual(DailyAssignment.objects.count(), 1)

    def test_teacher_must_own_classroom(self):
        with self.assertRaisesMessage(ValidationError, "own classroom"):
            assign_activity(self.other_child, self.a1, DAY, self.teacher)

    def test_non_teacher_rejected(self):
        with self.assertRaises(ValidationError):
            assign_activity(self.child, self.a1, DAY, self.admin)

    def test_activity_allowed_rules(self):
        others_pending = self.make_activity("TheirPending", status="PENDING", created_by=self.teacher2)
        own_pending = self.make_activity("MyPending", status="PENDING", created_by=self.teacher)
        removed = self.make_activity("Gone", status="REMOVED", created_by=self.teacher)
        with self.assertRaisesMessage(ValidationError, "not available"):
            assign_activity(self.child, others_pending, DAY, self.teacher)
        with self.assertRaisesMessage(ValidationError, "not available"):
            assign_activity(self.child, removed, DAY, self.teacher)
        assign_activity(self.child, own_pending, DAY, self.teacher)  # own is allowed
        assign_activity(self.child, self.a1, DAY, self.teacher)  # approved is allowed

    def test_batch_minimum_two(self):
        with self.assertRaisesMessage(ValidationError, "at least 2"):
            assign_activities(self.child, [self.a1], DAY, self.teacher)
        self.assertEqual(DailyAssignment.objects.count(), 0)

    def test_batch_allows_completing_to_two(self):
        assign_activity(self.child, self.a1, DAY, self.teacher)
        assign_activities(self.child, [self.a2], DAY, self.teacher)
        self.assertEqual(DailyAssignment.objects.filter(child=self.child, date=DAY).count(), 2)

    def test_batch_is_atomic(self):
        wrong = self.make_activity("Wrong", age_group=3)
        with self.assertRaises(ValidationError):
            assign_activities(self.child, [self.a1, wrong], DAY, self.teacher)
        self.assertEqual(DailyAssignment.objects.count(), 0)

    def test_get_assignments_for_child_date_range(self):
        for offset, act in enumerate((self.a1, self.a2, self.a3)):
            DailyAssignment.objects.create(
                child=self.child, activity=act, date=DAY + timedelta(days=offset), assigned_by=self.teacher
            )
        self.assertEqual(get_assignments_for_child(self.child, (DAY, DAY + timedelta(days=1))).count(), 2)
        self.assertEqual(get_assignments_for_child(self.child, DAY).count(), 1)
        self.assertEqual(get_assignments_for_child(self.child).count(), 3)
        self.assertEqual(get_assignments_for_child(self.other_child).count(), 0)

    @skipUnless(apps.is_installed("evaluations"), "evaluations app not installed yet")
    def test_cannot_delete_after_evaluation(self):
        Evaluation = apps.get_model("evaluations", "Evaluation")
        asg = DailyAssignment.objects.create(
            child=self.child, activity=self.a1, date=DAY, assigned_by=self.teacher
        )
        Evaluation.objects.create(
            assignment=asg, score=5, time_taken_sec=60, attempts=1,
            completion_status="COMPLETED", observations="x",
            developmental_objective="x", suggestions="x", home_activity="x",
            evaluated_at=timezone.now(),
        )
        with self.assertRaisesMessage(ValidationError, "already been evaluated"):
            delete_assignment(asg, self.teacher)
        self.assertTrue(DailyAssignment.objects.filter(pk=asg.pk).exists())

    def test_delete_without_evaluation(self):
        asg = DailyAssignment.objects.create(
            child=self.child, activity=self.a1, date=DAY, assigned_by=self.teacher
        )
        delete_assignment(asg, self.teacher)
        self.assertFalse(DailyAssignment.objects.filter(pk=asg.pk).exists())


class ViewTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.teacher)
        self.url = reverse("assignments:assign")

    def post(self, child, activities, day=DAY):
        return self.client.post(
            self.url,
            {"child": child.pk, "date": day.isoformat(), "activities": [a.pk for a in activities]},
        )

    def test_valid_post_creates_and_redirects(self):
        resp = self.post(self.child, [self.a1, self.a2])
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(DailyAssignment.objects.filter(child=self.child, date=DAY).count(), 2)
        self.assertTrue(
            DailyAssignment.objects.filter(assigned_by=self.teacher).count() == 2
        )

    def test_service_error_shown_as_form_error(self):
        wrong = self.make_activity("Wrong", age_group=5)
        resp = self.post(self.child, [self.a1, wrong])
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "age group")
        self.assertEqual(DailyAssignment.objects.count(), 0)

    def test_max_three_error_shown(self):
        for a in (self.a1, self.a2, self.a3):
            assign_activity(self.child, a, DAY, self.teacher)
        resp = self.post(self.child, [self.a4])
        self.assertContains(resp, "maximum is 3")

    def test_duplicate_error_shown(self):
        assign_activity(self.child, self.a1, DAY, self.teacher)
        resp = self.post(self.child, [self.a1, self.a2])
        self.assertContains(resp, "already assigned")
        self.assertEqual(DailyAssignment.objects.count(), 1)

    def test_cannot_post_for_other_classroom_child(self):
        resp = self.post(self.other_child, [self.a1, self.a2])
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(DailyAssignment.objects.count(), 0)

    def test_preselect_query_params(self):
        resp = self.client.get(f"{self.url}?activity={self.a1.pk}&child={self.child.pk}")
        form = resp.context["form"]
        self.assertEqual(form.initial["child"], self.child.pk)
        self.assertEqual(form.initial["activities"], [self.a1.pk])

    def test_preselect_ignores_foreign_child_and_garbage(self):
        resp = self.client.get(f"{self.url}?activity=abc&child={self.other_child.pk}")
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("child", resp.context["form"].initial)

    def test_child_day_lists_and_delete_flow(self):
        asg = DailyAssignment.objects.create(
            child=self.child, activity=self.a1, date=DAY, assigned_by=self.teacher
        )
        day_url = reverse("assignments:child_day", args=[self.child.pk]) + f"?date={DAY.isoformat()}"
        self.assertContains(self.client.get(day_url), "Act1")
        resp = self.client.post(reverse("assignments:delete", args=[asg.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(DailyAssignment.objects.filter(pk=asg.pk).exists())




#test import for classroom assignment
from accounts.models import ApprovalStatus, Role, User
from assignments.models import DailyAssignment
from assignments.services import assign_activities_to_classroom
from children.models import Child, Classroom


class ClassroomAssignmentTests(TestCase):
    def setUp(self):
        mk = User.objects.create_user
        self.teacher = mk("cl_t", password="pw12345!", role=Role.TEACHER,
                          approval_status=ApprovalStatus.APPROVED)
        self.other = mk("cl_o", password="pw12345!", role=Role.TEACHER,
                        approval_status=ApprovalStatus.APPROVED)
        self.room = Classroom.objects.create(name="R4", age_group=4, teacher=self.teacher)
        self.other_room = Classroom.objects.create(name="R5", age_group=4, teacher=self.other)
        self.c1 = Child.objects.create(full_name="A Child", date_of_birth="2021-01-01", classroom=self.room)
        self.c2 = Child.objects.create(full_name="B Child", date_of_birth="2021-02-01", classroom=self.room)
        cat = ActivityCategory.objects.create(name="Cat")

        def act(title, age=4):
            return Activity.objects.create(
                title=title, description="d", instructions="i", objective="o", category=cat,
                age_group=age, est_minutes=5, created_by=self.teacher,
                status=Activity.Status.APPROVED,
            )

        self.a1, self.a2 = act("A1"), act("A2")
        self.wrong_age = act("Wrong", age=3)
        self.day = _date(2026, 12, 9)

    def test_assigns_every_child(self):
        r = assign_activities_to_classroom(self.room, [self.a1, self.a2], self.day, self.teacher)
        self.assertEqual(len(r["assigned"]), 2)
        self.assertEqual(r["skipped"], [])
        self.assertEqual(DailyAssignment.objects.count(), 4)

    def test_full_child_is_skipped_others_assigned(self):
        cat = self.a1.category
        for i in range(3):
            extra = Activity.objects.create(
                title=f"X{i}", description="d", instructions="i", objective="o", category=cat,
                age_group=4, est_minutes=5, created_by=self.teacher, status=Activity.Status.APPROVED,
            )
            DailyAssignment.objects.create(child=self.c2, activity=extra, date=self.day,
                                           assigned_by=self.teacher)
        r = assign_activities_to_classroom(self.room, [self.a1, self.a2], self.day, self.teacher)
        self.assertEqual([c.pk for c in r["assigned"]], [self.c1.pk])
        self.assertEqual([c.pk for c, _ in r["skipped"]], [self.c2.pk])

    def test_wrong_age_activity_rejected(self):
        with self.assertRaises(ValidationError):
            assign_activities_to_classroom(self.room, [self.a1, self.wrong_age], self.day, self.teacher)
        self.assertEqual(DailyAssignment.objects.count(), 0)

    def test_other_teachers_classroom_rejected(self):
        with self.assertRaises(ValidationError):
            assign_activities_to_classroom(self.other_room, [self.a1, self.a2], self.day, self.teacher)

    def test_view_post_and_access(self):
        url = reverse("assignments:assign_classroom")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.teacher)
        resp = self.client.post(url, {
            "classroom": self.room.pk, "date": self.day.isoformat(),
            "activities": [self.a1.pk, self.a2.pk],
        })
        self.assertRedirects(resp, reverse("children:child_list"))
        self.assertEqual(DailyAssignment.objects.count(), 4)


