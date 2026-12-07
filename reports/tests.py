from datetime import date, timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.models import ApprovalStatus, Role, User
from activities.models import Activity, ActivityCategory
from assignments.models import DailyAssignment
from children.models import AgeGroup, Child, Classroom
from evaluations.models import Evaluation

from .services import get_child_progress


class ChildProgressTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="progress-teacher",
            password="test-password",
            role=Role.TEACHER,
            approval_status=ApprovalStatus.APPROVED,
        )
        self.parent = User.objects.create_user(
            username="progress-parent",
            password="test-password",
            role=Role.PARENT,
            approval_status=ApprovalStatus.APPROVED,
        )
        self.classroom = Classroom.objects.create(
            name="Progress room",
            age_group=AgeGroup.THREE,
            teacher=self.teacher,
        )
        self.child = Child.objects.create(
            full_name="Progress child",
            date_of_birth=date(2023, 1, 1),
            classroom=self.classroom,
            parent=self.parent,
        )
        self.empty_child = Child.objects.create(
            full_name="Empty child",
            date_of_birth=date(2023, 2, 1),
            classroom=self.classroom,
        )
        self.start_date = timezone.localdate() - timedelta(days=2)
        self.end_date = timezone.localdate()
        self.now = timezone.now()
        self.motor_category = ActivityCategory.objects.create(name="Gross motor")
        self.cognitive_category = ActivityCategory.objects.create(name="Cognitive")

        evaluation_rows = [
            (self.start_date, self.motor_category, 4, 30, 1),
            (self.start_date + timedelta(days=1), self.motor_category, 6, 60, 2),
            (self.end_date, self.cognitive_category, 8, 90, 1),
            (self.end_date, self.cognitive_category, 10, 120, 2),
            (self.end_date, self.motor_category, 8, 150, 3),
            (self.end_date, self.cognitive_category, 10, 180, 3),
        ]
        for index, (assignment_date, category, score, duration, attempts) in enumerate(
            evaluation_rows, start=1
        ):
            assignment = self.create_assignment(
                f"Evaluated activity {index}", category, assignment_date
            )
            Evaluation.objects.create(
                assignment=assignment,
                score=score,
                time_taken_sec=duration,
                attempts=attempts,
                completion_status=Evaluation.CompletionStatus.COMPLETED,
                observations=f"Observation {index}",
                suggestions=f"Suggestion {index}",
                home_activity=f"Home activity {index}",
                evaluated_at=self.now + timedelta(seconds=index),
            )

        self.create_assignment("Pending activity", self.motor_category, self.end_date)
        outside_assignment = self.create_assignment(
            "Outside range activity",
            self.motor_category,
            self.end_date + timedelta(days=1),
        )
        Evaluation.objects.create(
            assignment=outside_assignment,
            score=0,
            time_taken_sec=999,
            attempts=9,
            completion_status=Evaluation.CompletionStatus.COMPLETED,
            observations="Outside observation",
            suggestions="Outside suggestion",
            home_activity="Outside activity",
            evaluated_at=self.now + timedelta(days=1),
        )

    def create_assignment(self, title, category, assignment_date):
        activity = Activity.objects.create(
            title=title,
            description="Progress test activity.",
            instructions="Complete the activity.",
            objective="Practice a skill.",
            category=category,
            age_group=AgeGroup.THREE,
            est_minutes=5,
            created_by=self.teacher,
            status=Activity.Status.APPROVED,
        )
        return DailyAssignment.objects.create(
            child=self.child,
            activity=activity,
            date=assignment_date,
            assigned_by=self.teacher,
        )

    def test_returns_progress_metrics_for_inclusive_date_range(self):
        progress = get_child_progress(self.child, self.start_date, self.end_date)

        self.assertEqual(progress["total_assigned"], 7)
        self.assertEqual(progress["total_evaluated"], 6)
        self.assertEqual(progress["completion_rate"], 85.71)
        self.assertAlmostEqual(progress["average_score"], 46 / 6)
        self.assertEqual(
            progress["average_score_per_category"],
            {
                "Cognitive": 28 / 3,
                "Gross motor": 6.0,
            },
        )
        self.assertEqual(
            progress["score_trend"],
            [
                (self.start_date, 4.0),
                (self.start_date + timedelta(days=1), 6.0),
                (self.end_date, 9.0),
            ],
        )
        self.assertEqual(progress["average_time_taken_sec"], 105.0)
        self.assertEqual(progress["average_attempts"], 2.0)
        self.assertEqual(
            progress["latest_observations"],
            [f"Observation {index}" for index in range(6, 1, -1)],
        )
        self.assertEqual(
            progress["latest_suggestions"],
            [f"Suggestion {index}" for index in range(6, 1, -1)],
        )
        self.assertEqual(
            progress["latest_home_activities"],
            [f"Home activity {index}" for index in range(6, 1, -1)],
        )

    def test_returns_empty_safe_values_when_no_assignments_exist(self):
        empty_range_start = self.end_date + timedelta(days=2)

        progress = get_child_progress(
            self.empty_child,
            empty_range_start,
            empty_range_start + timedelta(days=7),
        )

        self.assertEqual(
            progress,
            {
                "total_assigned": 0,
                "total_evaluated": 0,
                "completion_rate": 0,
                "average_score": 0,
                "average_score_per_category": {},
                "score_trend": [],
                "average_time_taken_sec": 0,
                "average_attempts": 0,
                "latest_observations": [],
                "latest_suggestions": [],
                "latest_home_activities": [],
            },
        )
