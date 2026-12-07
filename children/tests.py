from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from . import services
from .forms import ChildForm
from .models import Child, Classroom

User = get_user_model()
PW = "pass12345"


def make_user(username, role, status="APPROVED"):
    return User.objects.create_user(
        username=username, password=PW, role=role,
        full_name=username.title(), approval_status=status,
    )


class BaseCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("admin1", "ADMIN")
        cls.t1 = make_user("teacher1", "TEACHER")
        cls.t2 = make_user("teacher2", "TEACHER")
        cls.parent = make_user("parent1", "PARENT")
        cls.parent_pending = make_user("parent2", "PARENT", status="PENDING")
        cls.c1 = Classroom.objects.create(name="Sun", age_group=3, teacher=cls.t1)
        cls.c2 = Classroom.objects.create(name="Moon", age_group=4, teacher=cls.t2)
        cls.ch1 = Child.objects.create(full_name="Amy", date_of_birth=date(2023, 1, 1), classroom=cls.c1)
        cls.ch2 = Child.objects.create(full_name="Ben", date_of_birth=date(2022, 1, 1), classroom=cls.c2)

    def urls(self):
        return [
            reverse("children:classroom_list"),
            reverse("children:classroom_create"),
            reverse("children:classroom_update", args=[self.c1.pk]),
            reverse("children:child_list"),
            reverse("children:child_create"),
            reverse("children:child_update", args=[self.ch1.pk]),
        ]


class RoleAccessTests(BaseCase):
    def test_anonymous_redirected_to_login(self):
        for url in self.urls():
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn("login", r["Location"])

    def test_parent_forbidden_everywhere(self):
        self.client.force_login(self.parent)
        for url in self.urls():
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_parent_cannot_post(self):
        self.client.force_login(self.parent)
        r = self.client.post(reverse("children:child_create"), {
            "full_name": "X", "date_of_birth": "2023-01-01", "classroom": self.c1.pk,
        })
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Child.objects.filter(full_name="X").exists())

    def test_teacher_allowed_on_own_objects(self):
        self.client.force_login(self.t1)
        for url in self.urls():
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_admin_allowed(self):
        self.client.force_login(self.admin)
        for url in self.urls():
            self.assertEqual(self.client.get(url).status_code, 200, url)


class OwnershipTests(BaseCase):
    def test_teacher_lists_only_own_classrooms_and_children(self):
        self.client.force_login(self.t1)
        r = self.client.get(reverse("children:classroom_list"))
        self.assertEqual(list(r.context["classrooms"]), [self.c1])
        r = self.client.get(reverse("children:child_list"))
        self.assertEqual(list(r.context["children_list"]), [self.ch1])

    def test_admin_lists_everything(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("children:classroom_list"))
        self.assertEqual(set(r.context["classrooms"]), {self.c1, self.c2})
        r = self.client.get(reverse("children:child_list"))
        self.assertEqual(set(r.context["children_list"]), {self.ch1, self.ch2})

    def test_teacher_cannot_edit_other_classroom(self):
        self.client.force_login(self.t1)
        url = reverse("children:classroom_update", args=[self.c2.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"name": "Hacked", "age_group": 3}).status_code, 404)
        self.c2.refresh_from_db()
        self.assertEqual(self.c2.name, "Moon")

    def test_teacher_cannot_edit_other_child(self):
        self.client.force_login(self.t1)
        url = reverse("children:child_update", args=[self.ch2.pk])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_teacher_cannot_put_child_in_other_classroom(self):
        self.client.force_login(self.t1)
        r = self.client.post(reverse("children:child_create"), {
            "full_name": "Zed", "date_of_birth": "2023-02-02", "classroom": self.c2.pk,
        })
        self.assertEqual(r.status_code, 200)
        self.assertIn("classroom", r.context["form"].errors)
        self.assertFalse(Child.objects.filter(full_name="Zed").exists())

    def test_teacher_classroom_owner_forced_to_self(self):
        self.client.force_login(self.t1)
        r = self.client.post(reverse("children:classroom_create"), {
            "name": "New", "age_group": 5, "teacher": self.t2.pk,
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Classroom.objects.get(name="New").teacher, self.t1)

    def test_admin_can_create_classroom_for_teacher(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("children:classroom_create"), {
            "name": "Star", "age_group": 5, "teacher": self.t2.pk,
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Classroom.objects.get(name="Star").teacher, self.t2)

    def test_admin_can_edit_any_child(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("children:child_update", args=[self.ch2.pk]), {
            "full_name": "Ben R", "date_of_birth": "2022-01-01", "classroom": self.c2.pk,
        })
        self.assertEqual(r.status_code, 302)
        self.ch2.refresh_from_db()
        self.assertEqual(self.ch2.full_name, "Ben R")


class ParentLinkTests(BaseCase):
    def test_parent_field_limited_to_approved_parents(self):
        self.client.force_login(self.t1)
        r = self.client.get(reverse("children:child_create"))
        qs = r.context["form"].fields["parent"].queryset
        self.assertIn(self.parent, qs)
        self.assertNotIn(self.parent_pending, qs)
        self.assertNotIn(self.t1, qs)
        self.assertNotIn(self.admin, qs)

    def test_teacher_can_link_parent(self):
        self.client.force_login(self.t1)
        r = self.client.post(reverse("children:child_update", args=[self.ch1.pk]), {
            "full_name": "Amy", "date_of_birth": "2023-01-01",
            "classroom": self.c1.pk, "parent": self.parent.pk,
        })
        self.assertEqual(r.status_code, 302)
        self.ch1.refresh_from_db()
        self.assertEqual(self.ch1.parent, self.parent)

    def test_admin_can_link_parent(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("children:child_update", args=[self.ch2.pk]), {
            "full_name": "Ben", "date_of_birth": "2022-01-01",
            "classroom": self.c2.pk, "parent": self.parent.pk,
        })
        self.assertEqual(r.status_code, 302)
        self.ch2.refresh_from_db()
        self.assertEqual(self.ch2.parent, self.parent)

    def test_pending_parent_rejected(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("children:child_create"), {
            "full_name": "Cat", "date_of_birth": "2023-03-03",
            "classroom": self.c1.pk, "parent": self.parent_pending.pk,
        })
        self.assertEqual(r.status_code, 200)
        self.assertIn("parent", r.context["form"].errors)

    def test_parent_optional(self):
        self.client.force_login(self.t1)
        r = self.client.post(reverse("children:child_create"), {
            "full_name": "Dan", "date_of_birth": "2023-03-03", "classroom": self.c1.pk,
        })
        self.assertEqual(r.status_code, 302)
        self.assertIsNone(Child.objects.get(full_name="Dan").parent)


class AgeGroupRuleTests(BaseCase):
    def test_age_group_comes_from_classroom(self):
        self.assertEqual(services.child_age_group(self.ch1), 3)
        self.ch1.classroom = self.c2
        self.assertEqual(services.child_age_group(self.ch1), 4)

    def test_child_form_has_no_age_group_field(self):
        form = ChildForm(user=self.admin)
        self.assertNotIn("age_group", form.fields)

    def test_future_birth_date_rejected(self):
        self.client.force_login(self.admin)
        future = (date.today() + timedelta(days=30)).isoformat()
        r = self.client.post(reverse("children:child_create"), {
            "full_name": "Fut", "date_of_birth": future, "classroom": self.c1.pk,
        })
        self.assertEqual(r.status_code, 200)
        self.assertIn("date_of_birth", r.context["form"].errors)

# Create your tests here.
