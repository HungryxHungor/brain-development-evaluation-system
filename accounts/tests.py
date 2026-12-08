from django.test import TestCase
from django.urls import reverse

from accounts.models import ApprovalStatus, Role, User


class ProfileEditTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            "pt", password="pw12345!", role=Role.TEACHER,
            approval_status=ApprovalStatus.APPROVED, full_name="Old Name",
        )
        self.url = reverse("accounts:profile")

    def test_anonymous_redirected(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_user_can_update_name_and_email(self):
        self.client.force_login(self.user)
        self.client.post(self.url, {"full_name": "New Name", "email": "n@example.com"})
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "New Name")
        self.assertEqual(self.user.email, "n@example.com")

    def test_role_and_status_cannot_be_changed(self):
        self.client.force_login(self.user)
        self.client.post(self.url, {
            "full_name": "X", "email": "x@example.com",
            "role": Role.ADMIN, "approval_status": ApprovalStatus.REJECTED,
        })
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, Role.TEACHER)
        self.assertEqual(self.user.approval_status, ApprovalStatus.APPROVED)