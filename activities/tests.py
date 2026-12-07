from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Activity, ActivityCategory

User = get_user_model()
PW = "pw12345!xyz"


def make_user(username, role):
    return User.objects.create_user(
        username=username, password=PW, role=role, full_name=username,
        approval_status="APPROVED",
    )


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("admin1", "ADMIN")
        cls.teacher = make_user("teacher1", "TEACHER")
        cls.teacher2 = make_user("teacher2", "TEACHER")
        cls.parent = make_user("parent1", "PARENT")
        cls.cat = ActivityCategory.objects.create(name="Motor")
        cls.cat2 = ActivityCategory.objects.create(name="Language")

    def make_activity(self, **kw):
        data = dict(
            title="Stacking blocks", description="Stack blocks", instructions="Do it",
            materials="Blocks", objective="Fine motor", category=self.cat, age_group=3,
            est_minutes=10, source_type="LIBRARY", status="APPROVED", created_by=self.admin,
        )
        data.update(kw)
        return Activity.objects.create(**data)

    def login(self, user):
        self.client.login(username=user.username, password=PW)

    def assertDenied(self, resp):
        self.assertIn(resp.status_code, (302, 403))


class RoleAccessTests(Base):
    def test_anonymous_redirected(self):
        a = self.make_activity()
        for url in (
            reverse("activities:list"),
            reverse("activities:detail", args=[a.pk]),
            reverse("activities:admin_list"),
            reverse("activities:create"),
        ):
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_teacher_can_access_library_and_detail(self):
        a = self.make_activity()
        self.login(self.teacher)
        self.assertEqual(self.client.get(reverse("activities:list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("activities:detail", args=[a.pk])).status_code, 200)

    def test_parent_forbidden_everywhere(self):
        a = self.make_activity()
        self.login(self.parent)
        for url in (
            reverse("activities:list"),
            reverse("activities:detail", args=[a.pk]),
            reverse("activities:admin_list"),
            reverse("activities:create"),
            reverse("activities:edit", args=[a.pk]),
        ):
            resp = self.client.get(url)
            self.assertDenied(resp)

    def test_teacher_forbidden_on_admin_pages(self):
        a = self.make_activity()
        self.login(self.teacher)
        for url in (
            reverse("activities:admin_list"),
            reverse("activities:create"),
            reverse("activities:edit", args=[a.pk]),
        ):
            self.assertDenied(self.client.get(url))

    def test_teacher_cannot_post_create(self):
        self.login(self.teacher)
        resp = self.client.post(reverse("activities:create"), {"title": "x"})
        self.assertDenied(resp)
        self.assertEqual(Activity.objects.count(), 0)

    def test_admin_can_access_admin_pages(self):
        a = self.make_activity()
        self.login(self.admin)
        for url in (
            reverse("activities:admin_list"),
            reverse("activities:create"),
            reverse("activities:edit", args=[a.pk]),
            reverse("activities:detail", args=[a.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 200)


class AdminActivityRuleTests(Base):
    def form_data(self, **kw):
        data = dict(
            title="New one", description="d", instructions="i", materials="",
            objective="o", category=self.cat.pk, age_group=4, difficulty="EASY",
            est_minutes=8, reference_url="",
        )
        data.update(kw)
        return data

    def test_admin_create_forces_library_and_approved(self):
        self.login(self.admin)
        resp = self.client.post(
            reverse("activities:create"),
            self.form_data(status="DRAFT", source_type="TEACHER"),
        )
        self.assertRedirects(resp, reverse("activities:admin_list"))
        a = Activity.objects.get(title="New one")
        self.assertEqual(a.source_type, "LIBRARY")
        self.assertEqual(a.status, "APPROVED")
        self.assertEqual(a.created_by, self.admin)

    def test_category_must_exist(self):
        self.login(self.admin)
        resp = self.client.post(reverse("activities:create"), self.form_data(category=9999))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Activity.objects.exists())

    def test_admin_edit_keeps_library_approved_and_creator(self):
        a = self.make_activity(created_by=self.teacher)
        self.login(self.admin)
        resp = self.client.post(
            reverse("activities:edit", args=[a.pk]),
            self.form_data(title="Renamed", category=self.cat2.pk),
        )
        self.assertRedirects(resp, reverse("activities:admin_list"))
        a.refresh_from_db()
        self.assertEqual((a.title, a.category, a.status, a.source_type), ("Renamed", self.cat2, "APPROVED", "LIBRARY"))
        self.assertEqual(a.created_by, self.teacher)

    def test_admin_cannot_edit_teacher_activity_via_library_edit(self):
        a = self.make_activity(source_type="TEACHER", status="PENDING", created_by=self.teacher)
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("activities:edit", args=[a.pk])).status_code, 404)


class TeacherVisibilityTests(Base):
    def titles(self, resp):
        return {a.title for a in resp.context["activities"]}

    def test_sees_approved_and_own_any_status_only(self):
        self.make_activity(title="Approved lib")
        self.make_activity(title="Mine draft", source_type="TEACHER", status="DRAFT", created_by=self.teacher)
        self.make_activity(title="Mine pending", source_type="TEACHER", status="PENDING", created_by=self.teacher)
        self.make_activity(title="Other pending", source_type="TEACHER", status="PENDING", created_by=self.teacher2)
        self.make_activity(title="Other draft", source_type="TEACHER", status="DRAFT", created_by=self.teacher2)
        self.login(self.teacher)
        resp = self.client.get(reverse("activities:list"))
        self.assertEqual(self.titles(resp), {"Approved lib", "Mine draft", "Mine pending"})

    def test_removed_never_shown_even_if_own(self):
        self.make_activity(title="Gone lib", status="REMOVED")
        own = self.make_activity(title="Gone mine", source_type="TEACHER", status="REMOVED", created_by=self.teacher)
        self.login(self.teacher)
        resp = self.client.get(reverse("activities:list"))
        self.assertEqual(self.titles(resp), set())
        self.assertEqual(self.client.get(reverse("activities:detail", args=[own.pk])).status_code, 404)

    def test_detail_404_for_other_teachers_unapproved(self):
        other = self.make_activity(source_type="TEACHER", status="PENDING", created_by=self.teacher2)
        self.login(self.teacher)
        self.assertEqual(self.client.get(reverse("activities:detail", args=[other.pk])).status_code, 404)

    def test_detail_shows_objective_instructions_materials(self):
        a = self.make_activity(objective="OBJ-TEXT", instructions="INS-TEXT", materials="MAT-TEXT")
        self.login(self.teacher)
        resp = self.client.get(reverse("activities:detail", args=[a.pk]))
        for text in ("OBJ-TEXT", "INS-TEXT", "MAT-TEXT"):
            self.assertContains(resp, text)

    def test_assign_button_present_on_card(self):
        self.make_activity()
        self.login(self.teacher)
        resp = self.client.get(reverse("activities:list"))
        self.assertContains(resp, ">Assign</a>")


class SearchFilterPaginationTests(Base):
    def setUp(self):
        self.make_activity(title="Counting beads", description="numbers", category=self.cat, age_group=3)
        self.make_activity(title="Story time", description="Counting sheep tale", category=self.cat2, age_group=4)
        self.make_activity(title="Jumping", description="gross motor", category=self.cat, age_group=5)
        self.login(self.teacher)

    def get_titles(self, **params):
        resp = self.client.get(reverse("activities:list"), params)
        return {a.title for a in resp.context["activities"]}

    def test_keyword_searches_title_and_description(self):
        self.assertEqual(self.get_titles(q="counting"), {"Counting beads", "Story time"})

    def test_filter_by_category(self):
        self.assertEqual(self.get_titles(category=self.cat2.pk), {"Story time"})

    def test_filter_by_age_group(self):
        self.assertEqual(self.get_titles(age_group=5), {"Jumping"})

    def test_combined_filters(self):
        self.assertEqual(self.get_titles(q="counting", age_group=3), {"Counting beads"})

    def test_pagination(self):
        for i in range(10):
            self.make_activity(title=f"Extra {i:02d}", age_group=3)
        resp = self.client.get(reverse("activities:list"))
        self.assertEqual(len(resp.context["activities"]), 9)
        self.assertTrue(resp.context["is_paginated"])
        resp2 = self.client.get(reverse("activities:list"), {"page": 2})
        self.assertEqual(len(resp2.context["activities"]), 4)

# Create your tests here.
