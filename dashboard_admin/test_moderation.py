from django.core.exceptions import PermissionDenied
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import ApprovalStatus, Role, User
from activities.models import Activity, ActivityCategory
from dashboard_admin import services
from dashboard_admin.services import ContentActionError

PASSWORD = "Testpass#2026"
Status = Activity.Status


def make_user(username, role, **extra):
    extra.setdefault("full_name", username.replace("_", " ").title())
    return User.objects.create_user(
        username=username, password=PASSWORD, role=role,
        approval_status=ApprovalStatus.APPROVED, **extra,
    )


def make_activity(creator, category, title="Counting game", status=Status.PENDING, **extra):
    defaults = dict(
        description="d", instructions="i", objective="o", age_group=4, est_minutes=10,
        source_type=Activity.SourceType.TEACHER,
    )
    defaults.update(extra)
    return Activity.objects.create(
        title=title, category=category, created_by=creator, status=status, **defaults
    )


class ContentTestBase(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin1", "admin1@example.com", PASSWORD)
        self.teacher = make_user("teacher1", Role.TEACHER, full_name="Tina Teacher")
        self.parent = make_user("parent1", Role.PARENT)
        self.motor = ActivityCategory.objects.create(name="Motor skills")
        self.language = ActivityCategory.objects.create(name="Language")
        self.pending = make_activity(self.teacher, self.motor)


# ------------------------------------------------------------------ role access

class RoleAccessTests(ContentTestBase):
    def get_urls(self):
        return [
            reverse("dashboard_admin:category_list"),
            reverse("dashboard_admin:category_create"),
            reverse("dashboard_admin:category_rename", args=[self.language.pk]),
            reverse("dashboard_admin:moderation_queue"),
            reverse("dashboard_admin:activity_list"),
            reverse("dashboard_admin:activity_detail", args=[self.pending.pk]),
        ]

    def action_urls(self):
        urls = [reverse("dashboard_admin:category_delete", args=[self.language.pk])]
        urls += [
            reverse(f"dashboard_admin:{name}", args=[self.pending.pk])
            for name in ("activity_approve", "activity_reject", "activity_remove", "activity_restore")
        ]
        return urls

    def post_urls(self):
        return self.action_urls() + [
            reverse("dashboard_admin:category_create"),
            reverse("dashboard_admin:category_rename", args=[self.language.pk]),
        ]

    def assert_data_untouched(self):
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Status.PENDING)
        self.assertEqual(ActivityCategory.objects.count(), 2)
        self.assertTrue(ActivityCategory.objects.filter(name="Language").exists())

    def test_anonymous_is_redirected_to_login(self):
        login_url = reverse("accounts:login")
        for url in self.get_urls():
            with self.subTest(method="GET", url=url):
                self.assertRedirects(
                    self.client.get(url), f"{login_url}?next={url}", fetch_redirect_response=False
                )
        for url in self.post_urls():
            with self.subTest(method="POST", url=url):
                self.assertRedirects(
                    self.client.post(url, {"name": "Hacked"}),
                    f"{login_url}?next={url}", fetch_redirect_response=False,
                )
        self.assert_data_untouched()

    def _assert_forbidden_for(self, user):
        self.client.force_login(user)
        for url in self.get_urls():
            with self.subTest(method="GET", url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
        for url in self.post_urls():
            with self.subTest(method="POST", url=url):
                self.assertEqual(self.client.post(url, {"name": "Hacked"}).status_code, 403)
        self.assert_data_untouched()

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
        for url in self.action_urls():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 405)

    def test_post_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        response = client.post(reverse("dashboard_admin:activity_approve", args=[self.pending.pk]))
        self.assertEqual(response.status_code, 403)
        self.assert_data_untouched()


class EmptyTablesTests(TestCase):
    def test_pages_work_with_no_data(self):
        admin = User.objects.create_superuser("solo", "solo@example.com", PASSWORD)
        self.client.force_login(admin)
        for name in ("category_list", "category_create", "moderation_queue", "activity_list"):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(f"dashboard_admin:{name}")).status_code, 200)
        response = self.client.get(reverse("dashboard_admin:moderation_queue"))
        self.assertEqual(response.context["pending_count"], 0)


# ------------------------------------------------------------------ category service rules

class CategoryServiceTests(ContentTestBase):
    def test_create_normalizes_whitespace(self):
        category = services.create_category(self.admin, "  Fine   motor  ")
        self.assertEqual(category.name, "Fine motor")

    def test_create_blank_name_is_an_error(self):
        with self.assertRaisesMessage(ContentActionError, "required"):
            services.create_category(self.admin, "   ")

    def test_create_duplicate_is_an_error_case_insensitive(self):
        with self.assertRaisesMessage(ContentActionError, "already exists"):
            services.create_category(self.admin, "motor SKILLS")
        self.assertEqual(ActivityCategory.objects.count(), 2)

    def test_create_too_long_is_an_error(self):
        with self.assertRaisesMessage(ContentActionError, "at most 100"):
            services.create_category(self.admin, "x" * 101)

    def test_rename(self):
        services.rename_category(self.admin, self.language, "Speech")
        self.language.refresh_from_db()
        self.assertEqual(self.language.name, "Speech")

    def test_rename_case_only_change_is_allowed(self):
        services.rename_category(self.admin, self.language, "LANGUAGE")
        self.language.refresh_from_db()
        self.assertEqual(self.language.name, "LANGUAGE")

    def test_rename_to_existing_name_is_an_error(self):
        with self.assertRaisesMessage(ContentActionError, "already exists"):
            services.rename_category(self.admin, self.language, "Motor Skills")

    def test_rename_to_same_name_is_an_error(self):
        with self.assertRaisesMessage(ContentActionError, "already has that name"):
            services.rename_category(self.admin, self.language, "Language")

    def test_delete_empty_category(self):
        services.delete_category(self.admin, self.language)
        self.assertFalse(ActivityCategory.objects.filter(pk=self.language.pk).exists())

    def test_delete_category_with_activities_is_blocked(self):
        with self.assertRaisesMessage(ContentActionError, "cannot be deleted because it has 1 activity"):
            services.delete_category(self.admin, self.motor)
        self.assertTrue(ActivityCategory.objects.filter(pk=self.motor.pk).exists())

    def test_delete_category_with_only_removed_activities_is_blocked(self):
        archive = ActivityCategory.objects.create(name="Archive")
        make_activity(self.teacher, archive, "Old", Status.REMOVED)
        with self.assertRaisesMessage(ContentActionError, "cannot be deleted"):
            services.delete_category(self.admin, archive)
        self.assertTrue(ActivityCategory.objects.filter(pk=archive.pk).exists())

    def test_non_admin_actor_is_refused(self):
        with self.assertRaises(PermissionDenied):
            services.create_category(self.teacher, "Nope")
        with self.assertRaises(PermissionDenied):
            services.rename_category(self.teacher, self.language, "Nope")
        with self.assertRaises(PermissionDenied):
            services.delete_category(self.teacher, self.language)


# ------------------------------------------------------------------ activity service rules

class ApproveActivityTests(ContentTestBase):
    def test_approves_pending(self):
        services.approve_activity(self.admin, self.pending)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Status.APPROVED)

    def test_other_statuses_are_errors(self):
        for status in (Status.DRAFT, Status.APPROVED, Status.REMOVED):
            with self.subTest(status=status):
                activity = make_activity(self.teacher, self.motor, f"A {status}", status)
                with self.assertRaisesMessage(ContentActionError, "Only pending activities can be approved"):
                    services.approve_activity(self.admin, activity)
                activity.refresh_from_db()
                self.assertEqual(activity.status, status)

    def test_non_admin_actor_is_refused(self):
        with self.assertRaises(PermissionDenied):
            services.approve_activity(self.teacher, self.pending)


class RejectActivityTests(ContentTestBase):
    def test_rejects_pending_to_draft(self):
        services.reject_activity(self.admin, self.pending)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Status.DRAFT)

    def test_other_statuses_are_errors(self):
        for status in (Status.DRAFT, Status.APPROVED, Status.REMOVED):
            with self.subTest(status=status):
                activity = make_activity(self.teacher, self.motor, f"R {status}", status)
                with self.assertRaisesMessage(ContentActionError, "Only pending activities can be rejected"):
                    services.reject_activity(self.admin, activity)
                activity.refresh_from_db()
                self.assertEqual(activity.status, status)

    def test_non_admin_actor_is_refused(self):
        with self.assertRaises(PermissionDenied):
            services.reject_activity(self.teacher, self.pending)


class RemoveActivityTests(ContentTestBase):
    def test_removes_from_draft_pending_and_approved(self):
        for status in (Status.DRAFT, Status.PENDING, Status.APPROVED):
            with self.subTest(status=status):
                activity = make_activity(self.teacher, self.motor, f"X {status}", status)
                services.remove_activity(self.admin, activity)
                activity.refresh_from_db()
                self.assertEqual(activity.status, Status.REMOVED)

    def test_is_a_soft_delete(self):
        before = Activity.objects.count()
        services.remove_activity(self.admin, self.pending)
        self.assertEqual(Activity.objects.count(), before)

    def test_already_removed_is_an_error(self):
        services.remove_activity(self.admin, self.pending)
        with self.assertRaisesMessage(ContentActionError, "already removed"):
            services.remove_activity(self.admin, self.pending)

    def test_non_admin_actor_is_refused(self):
        with self.assertRaises(PermissionDenied):
            services.remove_activity(self.teacher, self.pending)


class RestoreActivityTests(ContentTestBase):
    def test_restores_removed_to_approved(self):
        activity = make_activity(self.teacher, self.motor, "Gone", Status.REMOVED)
        services.restore_activity(self.admin, activity)
        activity.refresh_from_db()
        self.assertEqual(activity.status, Status.APPROVED)

    def test_other_statuses_are_errors(self):
        for status in (Status.DRAFT, Status.PENDING, Status.APPROVED):
            with self.subTest(status=status):
                activity = make_activity(self.teacher, self.motor, f"S {status}", status)
                with self.assertRaisesMessage(ContentActionError, "Only removed activities can be restored"):
                    services.restore_activity(self.admin, activity)
                activity.refresh_from_db()
                self.assertEqual(activity.status, status)

    def test_non_admin_actor_is_refused(self):
        activity = make_activity(self.teacher, self.motor, "Gone", Status.REMOVED)
        with self.assertRaises(PermissionDenied):
            services.restore_activity(self.teacher, activity)


# ------------------------------------------------------------------ moderation queue views

class ModerationQueueTests(ContentTestBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.queue_url = reverse("dashboard_admin:moderation_queue")
        self.pending2 = make_activity(self.teacher, self.language, "Rhyme time")
        self.approved = make_activity(self.teacher, self.motor, "Approved one", Status.APPROVED)
        self.draft = make_activity(self.teacher, self.motor, "Draft one", Status.DRAFT)
        self.removed = make_activity(self.teacher, self.motor, "Removed one", Status.REMOVED)

    def test_lists_only_pending(self):
        response = self.client.get(self.queue_url)
        self.assertEqual(set(response.context["pending_activities"]), {self.pending, self.pending2})

    def test_header_shows_pending_count(self):
        response = self.client.get(self.queue_url)
        self.assertEqual(response.context["pending_count"], 2)
        self.assertContains(response, "Pending activities: 2")

    def test_shows_listed_fields(self):
        self.pending.source_type = Activity.SourceType.INTERNET
        self.pending.reference_url = "https://example.com/idea"
        self.pending.save()
        response = self.client.get(self.queue_url)
        for text in ("Counting game", "Tina Teacher", "Motor skills", "4 years", "Internet",
                     "https://example.com/idea"):
            self.assertContains(response, text)

    def test_creator_falls_back_to_username(self):
        nameless = make_user("no_name_teacher", Role.TEACHER, full_name="")
        make_activity(nameless, self.motor, "Mystery")
        self.assertContains(self.client.get(self.queue_url), "no_name_teacher")

    def test_non_http_reference_is_not_a_link(self):
        self.pending.reference_url = "ftp://example.com/file"
        self.pending.save()
        response = self.client.get(self.queue_url)
        self.assertNotContains(response, 'href="ftp://example.com/file"')

    def test_approve(self):
        response = self.client.post(
            reverse("dashboard_admin:activity_approve", args=[self.pending.pk]),
            {"next": self.queue_url}, follow=True,
        )
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Status.APPROVED)
        self.assertEqual(response.redirect_chain[-1][0], self.queue_url)
        self.assertContains(response, "was approved")

    def test_reject_returns_to_draft(self):
        self.client.post(
            reverse("dashboard_admin:activity_reject", args=[self.pending.pk]),
            {"next": self.queue_url},
        )
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Status.DRAFT)

    def test_approving_a_non_pending_activity_shows_error(self):
        response = self.client.post(
            reverse("dashboard_admin:activity_approve", args=[self.approved.pk]), follow=True
        )
        self.assertContains(response, "Only pending activities can be approved")
        self.approved.refresh_from_db()
        self.assertEqual(self.approved.status, Status.APPROVED)

    def test_unsafe_next_url_is_ignored(self):
        response = self.client.post(
            reverse("dashboard_admin:activity_approve", args=[self.pending.pk]),
            {"next": "https://evil.example/"},
        )
        self.assertRedirects(response, self.queue_url, fetch_redirect_response=False)

    def test_detail_shows_full_content_and_pending_actions(self):
        self.pending.description = "Kids stack ten blocks."
        self.pending.instructions = "Say each number aloud."
        self.pending.materials = "Wooden blocks"
        self.pending.objective = "Number sense"
        self.pending.save()
        response = self.client.get(reverse("dashboard_admin:activity_detail", args=[self.pending.pk]))
        for text in ("Kids stack ten blocks.", "Say each number aloud.", "Wooden blocks", "Number sense"):
            self.assertContains(response, text)
        self.assertContains(response, reverse("dashboard_admin:activity_approve", args=[self.pending.pk]))
        self.assertContains(response, reverse("dashboard_admin:activity_reject", args=[self.pending.pk]))
        self.assertNotContains(response, reverse("dashboard_admin:activity_restore", args=[self.pending.pk]))

    def test_detail_of_removed_activity_offers_restore_only(self):
        response = self.client.get(reverse("dashboard_admin:activity_detail", args=[self.removed.pk]))
        self.assertContains(response, reverse("dashboard_admin:activity_restore", args=[self.removed.pk]))
        self.assertNotContains(response, reverse("dashboard_admin:activity_remove", args=[self.removed.pk]))
        self.assertNotContains(response, reverse("dashboard_admin:activity_approve", args=[self.removed.pk]))


# ------------------------------------------------------------------ all-activities views

class AllActivitiesTests(ContentTestBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.list_url = reverse("dashboard_admin:activity_list")
        self.draft = make_activity(
            self.teacher, self.motor, "Draft puzzle", Status.DRAFT,
            age_group=3, source_type=Activity.SourceType.LIBRARY,
        )
        self.approved = make_activity(
            self.teacher, self.language, "Story time", Status.APPROVED,
            age_group=5, source_type=Activity.SourceType.LIBRARY,
        )
        self.removed = make_activity(
            self.teacher, self.motor, "Old rhyme", Status.REMOVED,
            age_group=4, source_type=Activity.SourceType.INTERNET,
        )

    def listed(self, **params):
        return set(self.client.get(self.list_url, params).context["activities"])

    def test_lists_all_statuses_including_removed(self):
        self.assertEqual(self.listed(), {self.pending, self.draft, self.approved, self.removed})

    def test_search_by_title(self):
        self.assertEqual(self.listed(q="story"), {self.approved})

    def test_filter_by_status(self):
        self.assertEqual(self.listed(status="REMOVED"), {self.removed})

    def test_filter_by_category(self):
        self.assertEqual(self.listed(category=self.language.pk), {self.approved})

    def test_filter_by_age_group(self):
        self.assertEqual(self.listed(age_group="3"), {self.draft})

    def test_filter_by_source_type(self):
        self.assertEqual(self.listed(source_type="INTERNET"), {self.removed})

    def test_combined_filters(self):
        self.assertEqual(self.listed(category=self.motor.pk, status="DRAFT", age_group="3"), {self.draft})

    def test_invalid_filter_values_are_ignored(self):
        everything = {self.pending, self.draft, self.approved, self.removed}
        self.assertEqual(
            self.listed(status="BOGUS", category="abc", age_group="9", source_type="NOPE"),
            everything,
        )

    def test_buttons_depend_on_status(self):
        response = self.client.get(self.list_url)
        self.assertContains(response, reverse("dashboard_admin:activity_remove", args=[self.approved.pk]))
        self.assertNotContains(response, reverse("dashboard_admin:activity_restore", args=[self.approved.pk]))
        self.assertContains(response, reverse("dashboard_admin:activity_restore", args=[self.removed.pk]))
        self.assertNotContains(response, reverse("dashboard_admin:activity_remove", args=[self.removed.pk]))

    def test_remove_is_soft_and_restore_approves(self):
        total = Activity.objects.count()
        self.client.post(reverse("dashboard_admin:activity_remove", args=[self.approved.pk]))
        self.approved.refresh_from_db()
        self.assertEqual(self.approved.status, Status.REMOVED)
        self.assertEqual(Activity.objects.count(), total)
        response = self.client.post(
            reverse("dashboard_admin:activity_restore", args=[self.approved.pk]), follow=True
        )
        self.approved.refresh_from_db()
        self.assertEqual(self.approved.status, Status.APPROVED)
        self.assertContains(response, "was restored")

    def test_removing_twice_shows_error(self):
        response = self.client.post(
            reverse("dashboard_admin:activity_remove", args=[self.removed.pk]), follow=True
        )
        self.assertContains(response, "already removed")

    def test_restoring_non_removed_shows_error(self):
        response = self.client.post(
            reverse("dashboard_admin:activity_restore", args=[self.draft.pk]), follow=True
        )
        self.assertContains(response, "Only removed activities can be restored")
        self.draft.refresh_from_db()
        self.assertEqual(self.draft.status, Status.DRAFT)

    def test_create_activity_placeholder_renders(self):
        # Disabled button now; a real link once activities:admin_create exists.
        self.assertContains(self.client.get(self.list_url), "New library activity")


# ------------------------------------------------------------------ category views

class CategoryViewTests(ContentTestBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.list_url = reverse("dashboard_admin:category_list")

    def test_list_shows_activity_counts(self):
        response = self.client.get(self.list_url)
        counts = {c.name: c.activity_count for c in response.context["categories"]}
        self.assertEqual(counts, {"Motor skills": 1, "Language": 0})

    def test_create(self):
        response = self.client.post(reverse("dashboard_admin:category_create"), {"name": "Music"})
        self.assertRedirects(response, self.list_url, fetch_redirect_response=False)
        self.assertTrue(ActivityCategory.objects.filter(name="Music").exists())

    def test_create_duplicate_shows_form_error(self):
        response = self.client.post(reverse("dashboard_admin:category_create"), {"name": "language"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("already exists", " ".join(response.context["form"].errors["name"]))
        self.assertEqual(ActivityCategory.objects.count(), 2)

    def test_create_blank_shows_form_error(self):
        response = self.client.post(reverse("dashboard_admin:category_create"), {"name": "  "})
        self.assertEqual(response.status_code, 200)
        self.assertIn("name", response.context["form"].errors)

    def test_rename_form_is_prefilled(self):
        response = self.client.get(reverse("dashboard_admin:category_rename", args=[self.language.pk]))
        self.assertEqual(response.context["form"].initial["name"], "Language")

    def test_rename(self):
        response = self.client.post(
            reverse("dashboard_admin:category_rename", args=[self.language.pk]), {"name": "Speech"}
        )
        self.assertRedirects(response, self.list_url, fetch_redirect_response=False)
        self.language.refresh_from_db()
        self.assertEqual(self.language.name, "Speech")

    def test_rename_to_existing_name_shows_form_error(self):
        response = self.client.post(
            reverse("dashboard_admin:category_rename", args=[self.language.pk]),
            {"name": "motor skills"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("already exists", " ".join(response.context["form"].errors["name"]))

    def test_delete_empty_category(self):
        self.client.post(reverse("dashboard_admin:category_delete", args=[self.language.pk]))
        self.assertFalse(ActivityCategory.objects.filter(pk=self.language.pk).exists())

    def test_delete_category_with_activities_shows_message(self):
        response = self.client.post(
            reverse("dashboard_admin:category_delete", args=[self.motor.pk]), follow=True
        )
        self.assertContains(response, "cannot be deleted")
        self.assertTrue(ActivityCategory.objects.filter(pk=self.motor.pk).exists())