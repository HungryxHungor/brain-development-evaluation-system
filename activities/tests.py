from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from activities import services
from activities.models import Activity, ActivityCategory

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


def make_activity(owner, title="Block tower", status=Activity.Status.PENDING, **kw):
    category = kw.pop("category", None) or ActivityCategory.objects.get_or_create(name="FineMotor and Creative Arts")[0]
    return Activity.objects.create(
        title=title,
        description="d",
        instructions="i",
        objective="o",
        category=category,
        age_group=3,
        est_minutes=10,
        created_by=owner,
        status=status,
        **kw,
    )


class BaseActivityTest(TestCase):
    def setUp(self):
        self.teacher = make_user("teacher1", "TEACHER")
        self.other_teacher = make_user("teacher2", "TEACHER")
        self.parent = make_user("parent1", "PARENT")
        self.admin = make_user("admin1", "ADMIN")
        self.category = ActivityCategory.objects.create(name="Language")
        self.payload = {
            "title": "Story circle",
            "description": "Children share a story.",
            "instructions": "Sit in a circle.",
            "materials": "",
            "objective": "Language development",
            "category": self.category.pk,
            "age_group": 4,
            "difficulty": "EASY",
            "est_minutes": 15,
            "reference_url": "",
        }


class MyActivityRoleAccessTests(BaseActivityTest):
    urls_get = ["activities:my_list", "activities:my_create"]

    def test_teacher_allowed(self):
        self.client.force_login(self.teacher)
        for name in self.urls_get:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_parent_and_admin_forbidden(self):
        for user in (self.parent, self.admin):
            self.client.force_login(user)
            for name in self.urls_get:
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    def test_anonymous_blocked(self):
        for name in self.urls_get:
            resp = self.client.get(reverse(name))
            self.assertIn(resp.status_code, (302, 403))

    def test_parent_and_admin_cannot_post_create(self):
        for user in (self.parent, self.admin):
            self.client.force_login(user)
            resp = self.client.post(reverse("activities:my_create"), self.payload)
            self.assertEqual(resp.status_code, 403)
        self.assertEqual(Activity.objects.count(), 0)

    def test_parent_and_admin_cannot_edit(self):
        activity = make_activity(self.teacher)
        for user in (self.parent, self.admin):
            self.client.force_login(user)
            resp = self.client.get(reverse("activities:my_edit", args=[activity.pk]))
            self.assertEqual(resp.status_code, 403)


class CreateActivityTests(BaseActivityTest):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.teacher)
        self.url = reverse("activities:my_create")

    def test_create_sets_pending_teacher_source(self):
        resp = self.client.post(self.url, self.payload)
        self.assertRedirects(resp, reverse("activities:my_list"))
        activity = Activity.objects.get()
        self.assertEqual(activity.status, Activity.Status.PENDING)
        self.assertEqual(activity.source_type, Activity.SourceType.TEACHER)
        self.assertEqual(activity.created_by, self.teacher)
        self.assertIsNone(activity.reference_url)

    def test_create_with_url_sets_internet_source(self):
        self.payload["reference_url"] = "https://example.com/activity"
        self.client.post(self.url, self.payload)
        activity = Activity.objects.get()
        self.assertEqual(activity.source_type, Activity.SourceType.INTERNET)
        self.assertEqual(activity.status, Activity.Status.PENDING)

    def test_invalid_url_rejected(self):
        self.payload["reference_url"] = "not a url"
        resp = self.client.post(self.url, self.payload)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("reference_url", resp.context["form"].errors)
        self.assertEqual(Activity.objects.count(), 0)

    def test_required_fields(self):
        for field in ("title", "description", "objective", "category", "age_group"):
            data = dict(self.payload)
            data[field] = ""
            resp = self.client.post(self.url, data)
            self.assertEqual(resp.status_code, 200, field)
            self.assertIn(field, resp.context["form"].errors, field)
        self.assertEqual(Activity.objects.count(), 0)

    def test_posted_status_and_source_are_ignored(self):
        self.payload.update({"status": "APPROVED", "source_type": "LIBRARY"})
        self.client.post(self.url, self.payload)
        activity = Activity.objects.get()
        self.assertEqual(activity.status, Activity.Status.PENDING)
        self.assertEqual(activity.source_type, Activity.SourceType.TEACHER)


class MyActivitiesListTests(BaseActivityTest):
    def test_shows_only_own_activities_with_status(self):
        make_activity(self.teacher, title="Mine one")
        make_activity(self.other_teacher, title="Theirs one")
        self.client.force_login(self.teacher)
        resp = self.client.get(reverse("activities:my_list"))
        self.assertContains(resp, "Mine one")
        self.assertContains(resp, "Pending")
        self.assertNotContains(resp, "Theirs one")

    def test_edit_link_only_for_editable(self):
        pending = make_activity(self.teacher, title="P")
        approved = make_activity(self.teacher, title="A", status=Activity.Status.APPROVED)
        self.client.force_login(self.teacher)
        resp = self.client.get(reverse("activities:my_list"))
        self.assertContains(resp, reverse("activities:my_edit", args=[pending.pk]))
        self.assertNotContains(resp, reverse("activities:my_edit", args=[approved.pk]))


class EditActivityTests(BaseActivityTest):
    def edit_url(self, activity):
        return reverse("activities:my_edit", args=[activity.pk])

    def test_edit_own_pending(self):
        activity = make_activity(self.teacher)
        self.client.force_login(self.teacher)
        self.payload["title"] = "Updated"
        resp = self.client.post(self.edit_url(activity), self.payload)
        self.assertRedirects(resp, reverse("activities:my_list"))
        activity.refresh_from_db()
        self.assertEqual(activity.title, "Updated")
        self.assertEqual(activity.status, Activity.Status.PENDING)

    def test_edit_own_draft(self):
        activity = make_activity(self.teacher, status=Activity.Status.DRAFT)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(self.edit_url(activity)).status_code, 200)

    def test_edit_url_toggles_source_type(self):
        activity = make_activity(self.teacher)
        self.client.force_login(self.teacher)
        self.payload["reference_url"] = "https://example.com/x"
        self.client.post(self.edit_url(activity), self.payload)
        activity.refresh_from_db()
        self.assertEqual(activity.source_type, Activity.SourceType.INTERNET)
        self.payload["reference_url"] = ""
        self.client.post(self.edit_url(activity), self.payload)
        activity.refresh_from_db()
        self.assertEqual(activity.source_type, Activity.SourceType.TEACHER)
        self.assertIsNone(activity.reference_url)

    def test_cannot_edit_approved_or_removed(self):
        self.client.force_login(self.teacher)
        for status in (Activity.Status.APPROVED, Activity.Status.REMOVED):
            activity = make_activity(self.teacher, status=status)
            self.assertEqual(self.client.get(self.edit_url(activity)).status_code, 403)
            self.payload["title"] = "Hacked"
            self.assertEqual(
                self.client.post(self.edit_url(activity), self.payload).status_code, 403
            )
            activity.refresh_from_db()
            self.assertNotEqual(activity.title, "Hacked")

    def test_cannot_edit_other_teachers_activity(self):
        activity = make_activity(self.other_teacher)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(self.edit_url(activity)).status_code, 404)
        self.assertEqual(
            self.client.post(self.edit_url(activity), self.payload).status_code, 404
        )


class VisibilityServiceTests(BaseActivityTest):
    def test_usable_activities_rule(self):
        own_pending = make_activity(self.teacher, title="own pending")
        own_removed = make_activity(self.teacher, title="own removed", status=Activity.Status.REMOVED)
        other_pending = make_activity(self.other_teacher, title="other pending")
        other_approved = make_activity(
            self.other_teacher, title="other approved", status=Activity.Status.APPROVED
        )
        usable = set(services.get_activities_usable_by_teacher(self.teacher))
        self.assertIn(own_pending, usable)
        self.assertIn(other_approved, usable)
        self.assertNotIn(other_pending, usable)
        self.assertNotIn(own_removed, usable)

    def test_other_teacher_sees_it_after_approval(self):
        activity = make_activity(self.teacher)
        self.assertNotIn(activity, services.get_activities_usable_by_teacher(self.other_teacher))
        activity.status = Activity.Status.APPROVED
        activity.save()
        self.assertIn(activity, services.get_activities_usable_by_teacher(self.other_teacher))