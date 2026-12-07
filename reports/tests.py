from datetime import date, timedelta
from io import BytesIO
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfReader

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


class ParentPortalTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="portal-teacher",
            password="test-password",
            role=Role.TEACHER,
            approval_status=ApprovalStatus.APPROVED,
        )
        self.parent = User.objects.create_user(
            username="portal-parent",
            password="test-password",
            role=Role.PARENT,
            approval_status=ApprovalStatus.APPROVED,
        )
        self.other_parent = User.objects.create_user(
            username="other-portal-parent",
            password="test-password",
            role=Role.PARENT,
            approval_status=ApprovalStatus.APPROVED,
        )
        self.other_teacher = User.objects.create_user(
            username="other-portal-teacher",
            password="test-password",
            role=Role.TEACHER,
            approval_status=ApprovalStatus.APPROVED,
        )
        self.admin = User.objects.create_user(
            username="portal-admin",
            password="test-password",
            role=Role.ADMIN,
            approval_status=ApprovalStatus.APPROVED,
        )
        classroom = Classroom.objects.create(
            name="Parent portal room",
            age_group=AgeGroup.THREE,
            teacher=self.teacher,
        )
        other_classroom = Classroom.objects.create(
            name="Other parent room",
            age_group=AgeGroup.THREE,
            teacher=self.teacher,
        )
        self.child = Child.objects.create(
            full_name="Parent's child",
            date_of_birth=date(2023, 1, 1),
            classroom=classroom,
            parent=self.parent,
        )
        self.other_child = Child.objects.create(
            full_name="Another parent's child",
            date_of_birth=date(2023, 2, 1),
            classroom=other_classroom,
            parent=self.other_parent,
        )
        outside_classroom = Classroom.objects.create(
            name="Outside classroom",
            age_group=AgeGroup.THREE,
            teacher=self.other_teacher,
        )
        self.outside_child = Child.objects.create(
            full_name="Outside classroom child",
            date_of_birth=date(2023, 3, 1),
            classroom=outside_classroom,
            parent=self.other_parent,
        )
        self.today = timezone.localdate()
        category = ActivityCategory.objects.create(name="Parent portal activities")
        self.activity = self.create_activity(
            "Shape sorting",
            category,
            objective="Sorting shapes helps build early problem-solving skills.",
        )
        self.assignment = DailyAssignment.objects.create(
            child=self.child,
            activity=self.activity,
            date=self.today,
            assigned_by=self.teacher,
        )
        Evaluation.objects.create(
            assignment=self.assignment,
            score=8,
            time_taken_sec=120,
            attempts=2,
            completion_status=Evaluation.CompletionStatus.COMPLETED,
            developmental_objective="Recognizing shapes and matching them.",
            observations="Matched most shapes independently.",
            suggestions="Offer a few shapes at a time.",
            home_activity="Sort buttons or blocks together.",
        )
        tomorrow_activity = self.create_activity(
            "Story time",
            category,
            objective="Listening to stories builds language skills.",
        )
        DailyAssignment.objects.create(
            child=self.child,
            activity=tomorrow_activity,
            date=self.today + timedelta(days=1),
            assigned_by=self.teacher,
        )

    def create_activity(self, title, category, objective):
        return Activity.objects.create(
            title=title,
            description=f"An enjoyable activity: {title.lower()}.",
            instructions="Complete the activity together.",
            materials="Everyday household items.",
            objective=objective,
            category=category,
            age_group=AgeGroup.THREE,
            est_minutes=10,
            created_by=self.teacher,
            status=Activity.Status.APPROVED,
        )

    def test_parent_dashboard_lists_only_their_own_children(self):
        self.client.force_login(self.parent)

        response = self.client.get(reverse("reports:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Parent&#x27;s child")
        self.assertNotContains(response, "Another parent&#x27;s child")
        self.assertContains(
            response,
            "This report supports teacher observation and is not a clinical or diagnostic assessment.",
        )

    def test_existing_parent_dashboard_url_opens_the_portal(self):
        self.client.force_login(self.parent)

        response = self.client.get(reverse("accounts:parent_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Your children's reports")

    def test_parent_without_linked_children_sees_friendly_message(self):
        unlinked_parent = User.objects.create_user(
            username="unlinked-parent",
            password="test-password",
            role=Role.PARENT,
            approval_status=ApprovalStatus.APPROVED,
        )
        self.client.force_login(unlinked_parent)

        response = self.client.get(reverse("reports:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No children are linked to your account yet.")

    def test_child_report_shows_daily_performance_and_teacher_feedback(self):
        self.client.force_login(self.parent)

        response = self.client.get(
            reverse("reports:child_daily", args=[self.child.pk]),
            {"date": self.today.isoformat()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Shape sorting")
        self.assertContains(response, "Score 8/10")
        self.assertContains(response, "Why this activity matters")
        self.assertContains(response, "Sorting shapes helps build early problem-solving skills.")
        self.assertContains(response, "Matched most shapes independently.")
        self.assertContains(response, "Offer a few shapes at a time.")
        self.assertContains(response, "Sort buttons or blocks together.")
        self.assertContains(
            response,
            "This report supports teacher observation and is not a clinical or diagnostic assessment.",
        )
        self.assertNotContains(response, "Story time")

    def test_parent_can_choose_another_date(self):
        self.client.force_login(self.parent)
        chosen_date = self.today + timedelta(days=1)

        response = self.client.get(
            reverse("reports:child_daily", args=[self.child.pk]),
            {"date": chosen_date.isoformat()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Story time")
        self.assertNotContains(response, "Shape sorting")

    def test_parent_cannot_open_another_parents_child_report(self):
        self.client.force_login(self.parent)

        response = self.client.get(
            reverse("reports:child_daily", args=[self.other_child.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_progress_report_uses_date_range_and_passes_chart_data_safely(self):
        self.client.force_login(self.parent)

        response = self.client.get(
            reverse("reports:child_progress", args=[self.child.pk]),
            {
                "start_date": self.today.isoformat(),
                "end_date": self.today.isoformat(),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "100.00%")
        self.assertContains(response, "8.0")
        self.assertContains(response, "Activities done")
        self.assertEqual(response.context["progress"]["total_evaluated"], 1)
        self.assertEqual(response.context["progress"]["total_assigned"], 1)
        self.assertContains(response, "Parent portal activities")
        self.assertContains(response, "id=\"progress-chart-data\"")
        self.assertContains(response, "cdn.jsdelivr.net/npm/chart.js")
        self.assertEqual(
            response.context["chart_data"],
            {
                "trend_labels": [self.today.isoformat()],
                "trend_scores": [8.0],
                "category_labels": ["Parent portal activities"],
                "category_scores": [8.0],
            },
        )
        self.assertContains(
            response,
            "This report supports teacher observation and is not a clinical or diagnostic assessment.",
        )

    def test_teacher_can_view_classroom_child_but_not_another_classroom(self):
        self.client.force_login(self.teacher)

        own_child_response = self.client.get(
            reverse("reports:child_progress", args=[self.child.pk])
        )
        outside_child_response = self.client.get(
            reverse("reports:child_progress", args=[self.outside_child.pk])
        )

        self.assertEqual(own_child_response.status_code, 200)
        self.assertEqual(outside_child_response.status_code, 404)

    def test_admin_can_view_any_child_progress_report(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("reports:child_progress", args=[self.outside_child.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Outside classroom child")

    def test_pdf_download_uses_report_permissions_and_filename(self):
        self.client.force_login(self.parent)
        url = reverse("reports:child_progress_pdf", args=[self.child.pk])
        date_range = {
            "start_date": self.today.isoformat(),
            "end_date": self.today.isoformat(),
        }

        response = self.client.get(url, date_range)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertEqual(
            response["Content-Disposition"],
            f'attachment; filename="progress_parents-child_{self.today.isoformat()}.pdf"',
        )
        self.assertTrue(response.content.startswith(b"%PDF"))
        pdf_reader = PdfReader(BytesIO(response.content))
        pdf_text = "\n".join(page.extract_text() or "" for page in pdf_reader.pages)
        self.assertIn("BRAIN DEVELOPMENT EVALUATION SYSTEM", pdf_text)
        self.assertIn("Parent's child", pdf_text)
        self.assertIn("Parent portal room", pdf_text)
        self.assertIn("3 years", pdf_text)
        self.assertIn(self.today.strftime("%B"), pdf_text)
        self.assertIn("Generated", pdf_text)
        self.assertIn("COMPLETION RATE", pdf_text)
        self.assertIn("100.0%", pdf_text)
        self.assertIn("Parent portal activities", pdf_text)
        self.assertRegex(pdf_text, r"Page 1 of \d+")
        self.assertIn("Matched most shapes independently.", pdf_text)
        self.assertIn("Offer a few shapes at a time.", pdf_text)
        self.assertIn("Sort buttons or blocks together.", pdf_text)
        self.assertIn(
            "This report supports teacher observation and is not a clinical or diagnostic assessment.",
            pdf_text,
        )
        self.assertTrue(pdf_reader.pages[0].images)
        self.assertEqual(
            self.client.get(
                reverse("reports:child_progress_pdf", args=[self.other_child.pk]),
                date_range,
            ).status_code,
            404,
        )

    def test_pdf_export_allows_teachers_and_admins_with_report_scope(self):
        pdf_url = reverse("reports:child_progress_pdf", args=[self.child.pk])
        outside_pdf_url = reverse(
            "reports:child_progress_pdf",
            args=[self.outside_child.pk],
        )
        with patch(
            "reports.views.build_progress_report_pdf",
            return_value=b"%PDF-test",
        ) as render_pdf:
            self.client.force_login(self.teacher)
            teacher_response = self.client.get(pdf_url)
            forbidden_teacher_response = self.client.get(outside_pdf_url)

            self.client.force_login(self.admin)
            admin_response = self.client.get(outside_pdf_url)

        self.assertEqual(teacher_response.status_code, 200)
        self.assertEqual(forbidden_teacher_response.status_code, 404)
        self.assertEqual(admin_response.status_code, 200)
        self.assertEqual(render_pdf.call_count, 2)
