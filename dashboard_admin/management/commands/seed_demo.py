from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, transaction
from django.db.models import ProtectedError, Q
from django.utils import timezone

from accounts.models import ApprovalStatus, Role, User
from children.models import Child, Classroom

# WARNING: demo credentials must not be used on a public deployment
# without changing this password (or not running seed_demo there at all).
DEMO_PASSWORD = "DemoPass123!"

DEMO_PREFIX = "demo_"
FIXTURE_NAME = "library"

# (username, full_name, role, approval_status, registration_note)
DEMO_USERS = [
    ("demo_admin", "Demo Admin", Role.ADMIN, ApprovalStatus.APPROVED, ""),
    ("demo_teacher1", "Farhana Akter", Role.TEACHER, ApprovalStatus.APPROVED, ""),
    ("demo_teacher2", "Mahmud Hasan", Role.TEACHER, ApprovalStatus.APPROVED, ""),
    ("demo_parent1", "Rubina Rahman", Role.PARENT, ApprovalStatus.APPROVED, ""),
    ("demo_parent2", "Shahin Hossain", Role.PARENT, ApprovalStatus.APPROVED, ""),
    ("demo_parent3", "Nasrin Karim", Role.PARENT, ApprovalStatus.APPROVED, ""),
    ("demo_parent4", "Jamal Sarker", Role.PARENT, ApprovalStatus.APPROVED, ""),
    ("demo_teacher_pending", "Sadia Islam", Role.TEACHER, ApprovalStatus.PENDING,
     "Kindergarten teacher, applying for access."),
    ("demo_parent_pending", "Kamal Uddin", Role.PARENT, ApprovalStatus.PENDING,
     "Parent of Zayan Uddin (age 4)."),
]

# (classroom name, age_group, teacher username)
DEMO_CLASSROOMS = [
    ("Demo Sunflowers (Age 3)", 3, "demo_teacher1"),
    ("Demo Butterflies (Age 4)", 4, "demo_teacher2"),
    ("Demo Rainbows (Age 5)", 5, "demo_teacher1"),
]

# (child name, age_group, extra days past the birthday, parent username)
DEMO_CHILDREN = [
    ("Aisha Rahman", 3, 120, "demo_parent1"),
    ("Rayan Hossain", 3, 200, "demo_parent2"),
    ("Nusrat Jahan Rahman", 4, 90, "demo_parent1"),
    ("Tahmid Karim", 4, 250, "demo_parent3"),
    ("Maryam Karim", 5, 60, "demo_parent3"),
    ("Ibrahim Sarker", 5, 180, "demo_parent4"),
]


def _dob_for_age(age, extra_days):
    """Date of birth that keeps the child at `age` years (extra_days must be 30-300)."""
    return timezone.localdate() - timedelta(days=365 * age + extra_days)


class Command(BaseCommand):
    help = "Create demo users, classrooms and children, and load the activity fixture."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete demo_ users and the classrooms/children linked to them, then re-seed.",
        )

    def handle(self, *args, **options):
        if options["reset"]:
            self._reset()

        created = {"users": 0, "classrooms": 0, "children": 0}
        with transaction.atomic():
            users = self._seed_users(created)
            classrooms = self._seed_classrooms(users, created)
            self._seed_children(users, classrooms, created)

        self._load_fixture()
        self._print_summary(created)

    # ---------- seeding ----------

    def _seed_users(self, created):
        password_hash = make_password(DEMO_PASSWORD)  # hash once, reuse
        users = {}
        for username, full_name, role, status, note in DEMO_USERS:
            defaults = {
                "full_name": full_name,
                "role": role,
                "approval_status": status,
                "registration_note": note,
                "email": f"{username}@example.com",
                "password": password_hash,
            }
            if role == Role.ADMIN:
                defaults.update(is_staff=True, is_superuser=True)
            user, was_created = User.objects.get_or_create(username=username, defaults=defaults)
            created["users"] += was_created
            users[username] = user
        return users

    def _seed_classrooms(self, users, created):
        classrooms = {}
        for name, age_group, teacher_username in DEMO_CLASSROOMS:
            classroom, was_created = Classroom.objects.get_or_create(
                name=name,
                defaults={"age_group": age_group, "teacher": users[teacher_username]},
            )
            created["classrooms"] += was_created
            classrooms[age_group] = classroom
        return classrooms

    def _seed_children(self, users, classrooms, created):
        for full_name, age_group, extra_days, parent_username in DEMO_CHILDREN:
            _, was_created = Child.objects.get_or_create(
                full_name=full_name,
                classroom=classrooms[age_group],
                defaults={
                    "date_of_birth": _dob_for_age(age_group, extra_days),
                    "parent": users[parent_username],
                },
            )
            created["children"] += was_created

    def _load_fixture(self):
        try:
            call_command("loaddata", FIXTURE_NAME, verbosity=0)
            self.stdout.write(self.style.SUCCESS(f"Loaded fixture '{FIXTURE_NAME}'."))
        except (CommandError, DatabaseError) as exc:
            self.stdout.write(self.style.WARNING(
                f"Could not load fixture '{FIXTURE_NAME}': {exc} (continuing without it)."
            ))

    # ---------- reset ----------

    def _reset(self):
        demo_user_ids = list(
            User.objects.filter(username__startswith=DEMO_PREFIX).values_list("id", flat=True)
        )
        if not demo_user_ids:
            self.stdout.write("Nothing to reset.")
            return
        try:
            with transaction.atomic():
                # Children cascade-delete their assignments and evaluations.
                children_deleted = Child.objects.filter(
                    Q(parent_id__in=demo_user_ids) | Q(classroom__teacher_id__in=demo_user_ids)
                ).delete()[0]
                classrooms_deleted = Classroom.objects.filter(
                    teacher_id__in=demo_user_ids
                ).delete()[0]
                users_deleted = User.objects.filter(id__in=demo_user_ids).delete()[0]
        except ProtectedError as exc:
            raise CommandError(
                "Reset aborted, nothing was deleted: a demo user still owns protected data "
                f"(for example activities they created). {exc}"
            )
        self.stdout.write(self.style.WARNING(
            f"Reset: removed {users_deleted} user rows, {classrooms_deleted} classroom rows, "
            f"{children_deleted} child rows (including cascaded records)."
        ))

    # ---------- output ----------

    def _print_summary(self, created):
        self.stdout.write(self.style.SUCCESS(
            f"Created this run: {created['users']} users, "
            f"{created['classrooms']} classrooms, {created['children']} children "
            "(existing records were left unchanged)."
        ))
        self.stdout.write("")
        self.stdout.write(f"Demo password for all demo users: {DEMO_PASSWORD}")
        self.stdout.write("Demo usernames:")
        for username, _, role, status, _ in DEMO_USERS:
            self.stdout.write(f"  {username:<22} {role.label:<8} {status.label}")
        self.stdout.write(self.style.WARNING(
            "Do not use these credentials on a public deployment without changing the password."
        ))