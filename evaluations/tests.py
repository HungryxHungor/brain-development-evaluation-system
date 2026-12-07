from datetime import date, timedelta

from django.core.exceptions import PermissionDenied
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import ApprovalStatus, Role, User
from activities.models import Activity, ActivityCategory
from assignments.models import DailyAssignment
from children.models import AgeGroup, Child, Classroom

from .models import Evaluation
from .services import submit_evaluation


class TeacherEvaluationTests(TestCase):
    def setUp(self):
        self.teacher = self.create_teacher("teacher")
        self.other_teacher = self.create_teacher("other-teacher")
        self.classroom = Classroom.objects.create(
            name="Room A", age_group=AgeGroup.THREE, teacher=self.teacher
        )
        self.child = Child.objects.create(
            full_name="Avery Child",
            date_of_birth=date(2023, 1, 1),
            classroom=self.classroom,
        )
        category = ActivityCategory.objects.create(name="Movement")
        activity = Activity.objects.create(
            title="Balance walk",
            description="Walk along a line.",
            instructions="Walk slowly.",
            objective="Practice balance.",
            category=category,
            age_group=AgeGroup.THREE,
            est_minutes=5,
            created_by=self.teacher,
            status=Activity.Status.APPROVED,
        )
        self.assignment = DailyAssignment.objects.create(
            child=self.child,
            activity=activity,
            date=timezone.localdate(),
            assigned_by=self.teacher,
        )

        other_classroom = Classroom.objects.create(
            name="Room B", age_group=AgeGroup.THREE, teacher=self.other_teacher
        )
        other_child = Child.objects.create(
            full_name="Other Child",
            date_of_birth=date(2023, 2, 1),
            classroom=other_classroom,
        )
        self.other_assignment = DailyAssignment.objects.create(
            child=other_child,
            activity=activity,
            date=timezone.localdate(),
            assigned_by=self.other_teacher,
        )

    @staticmethod
    def create_teacher(username):
        return User.objects.create_user(
            username=username,
            password="test-password",
            role=Role.TEACHER,
            approval_status=ApprovalStatus.APPROVED,
        )

    def evaluation_data(self, **overrides):
        data = {
            "score": 8,
            "time_taken_sec": 90,
            "attempts": 2,
            "completion_status": Evaluation.CompletionStatus.COMPLETED,
            "observations": "Maintained balance.",
            "developmental_objective": "Coordination",
            "suggestions": "Try again tomorrow.",
            "home_activity": "Walk along a floor line.",
        }
        data.update(overrides)
        return data

    def test_submit_creates_and_updates_single_evaluation(self):
        first = submit_evaluation(
            teacher=self.teacher,
            assignment=self.assignment,
            data=self.evaluation_data(),
        )
        updated = submit_evaluation(
            teacher=self.teacher,
            assignment=self.assignment,
            data=self.evaluation_data(score=9, observations="Improved."),
        )

        self.assertEqual(first.pk, updated.pk)
        self.assertEqual(Evaluation.objects.filter(assignment=self.assignment).count(), 1)
        self.assertEqual(updated.score, 9)
        self.assertEqual(updated.observations, "Improved.")

    def test_submit_rejects_non_classroom_teacher(self):
        with self.assertRaises(PermissionDenied):
            submit_evaluation(
                teacher=self.other_teacher,
                assignment=self.assignment,
                data=self.evaluation_data(),
            )

    def test_assignment_list_is_teacher_scoped_and_shows_status(self):
        Evaluation.objects.create(assignment=self.assignment, **self.evaluation_data())
        self.client.force_login(self.teacher)

        response = self.client.get(reverse("evaluations:today"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Avery Child")
        self.assertContains(response, "Balance walk")
        self.assertContains(response, "Evaluated")
        self.assertNotContains(response, "Other Child")

    def test_assignment_list_uses_the_chosen_date(self):
        self.client.force_login(self.teacher)
        chosen_date = timezone.localdate() + timedelta(days=1)

        response = self.client.get(
            reverse("evaluations:today"),
            {"date": chosen_date.isoformat()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No assignments for your children")
        self.assertContains(response, chosen_date.isoformat())

    def test_teacher_can_submit_evaluation_and_cannot_open_another_classroom_assignment(self):
        self.client.force_login(self.teacher)

        response = self.client.post(
            reverse("evaluations:evaluate", args=[self.assignment.pk]),
            self.evaluation_data(),
        )

        self.assertRedirects(
            response,
            f"{reverse('evaluations:today')}?date={self.assignment.date.isoformat()}",
        )
        self.assertEqual(Evaluation.objects.filter(assignment=self.assignment).count(), 1)
        self.assertEqual(
            self.client.get(
                reverse("evaluations:evaluate", args=[self.other_assignment.pk])
            ).status_code,
            404,
        )

    def test_invalid_evaluation_is_not_saved(self):
        self.client.force_login(self.teacher)

        response = self.client.post(
            reverse("evaluations:evaluate", args=[self.assignment.pk]),
            self.evaluation_data(score=11, attempts=0),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Evaluation.objects.filter(assignment=self.assignment).exists())
        self.assertContains(response, "Ensure this value is less than or equal to 10.")
