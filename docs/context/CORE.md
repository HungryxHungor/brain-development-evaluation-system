```
# Project: Brain Development Evaluation System (children aged 3-5)
Academic SE project. Not a clinical/diagnostic tool; every report page
must show the disclaimer: "This report supports teacher observation and
is not a clinical or diagnostic assessment."

## Stack
Python 3, Django, Django templates, Bootstrap 5, SQLite (dev),
Chart.js (CDN) for on-screen charts, small vanilla JS only.
No React, no REST API, no new packages unless approved by Member A.

## Folder structure
config/            settings.py, root urls.py
accounts/ children/ activities/ assignments/ evaluations/ reports/ dashboard_admin/
Each app: models.py, forms.py, views.py, urls.py, services.py, tests.py,
          templates/<app>/<page>.html
templates/base.html  (shared layout; all pages extend it, block name: content)
static/css, static/js

## Naming rules
snake_case for functions/variables, PascalCase for classes.
Class-based views named <Thing><Action>View (ActivityListView).
URL names namespaced: app_name = "activities" -> {% url 'activities:list' %}
Business logic goes in services.py, never in views or templates.

## Roles and access
User.role in {ADMIN, TEACHER, PARENT}.
Mixins in accounts/permissions.py: AdminRequiredMixin,
TeacherRequiredMixin, ParentRequiredMixin.
Every query is filtered by ownership: parents see only their own child;
teachers see only their own classroom's children.

## Rules
Age rule: an activity can be assigned only if activity.age_group equals
the child's classroom.age_group.
Evaluation rule: only the teacher of the child's classroom can create or
edit that child's evaluation; one evaluation per assignment.
Parent link: Child.parent is set by the admin (or a teacher) in the
child form, in children/ (owned by B).

## Models (fields shown; all have id PK)
accounts.User(AbstractUser): role, full_name,
  approval_status(PENDING/APPROVED/REJECTED), registration_note(optional text,
  e.g. a parent writes their child's name to help the admin link them)
children.Classroom: name, age_group(3/4/5), teacher FK User
children.Child: full_name, date_of_birth, classroom FK, parent FK User
activities.ActivityCategory: name
activities.Activity: title, description, instructions, materials,
  objective, category FK, age_group(3/4/5), difficulty, est_minutes,
  source_type(LIBRARY/TEACHER/INTERNET), reference_url(null),
  created_by FK User, status(DRAFT/PENDING/APPROVED/REMOVED)
assignments.DailyAssignment: child FK, activity FK, date, assigned_by FK User
  UNIQUE(child, activity, date); max 3 per child per day (in services.py)
evaluations.Evaluation: assignment OneToOne, score(0-10), time_taken_sec,
  attempts(>=1), completion_status(COMPLETED/PARTIAL/NOT_COMPLETED),
  observations, developmental_objective, suggestions, home_activity,
  evaluated_at

## Versions
Python 3.11.9, Django 5.2.19, djangorestframework 3.18.3, sqlparse==0.6.1, tzdata==2026.6

## Accounts
Public registration for TEACHER and PARENT roles only. New users start
with approval_status=PENDING and cannot log in until an admin sets
APPROVED. REJECTED users cannot log in. ADMIN accounts are created only
via createsuperuser or by an existing admin. After approving a parent,
the admin links them to their child (Child.parent).

## API
Django REST Framework under /api/v1/. Session + Token auth.
Per app: serializers.py, api_views.py, api_urls.py (create only when
building that endpoint). API views must call services.py functions and
apply the same ownership filtering as HTML views. Permission classes
IsAdminRole / IsTeacherRole / IsParentRole live in accounts/permissions.py.
No business logic in serializers or API views.


## Output rules for Claude
Give complete files, one labeled code block per file. No explanations of
basic concepts. Do not change models listed above without saying so.

## Foundation facts (from accounts)

Role mixins: AdminRequiredMixin, TeacherRequiredMixin, ParentRequiredMixin (from accounts.permissions import ...)
DRF permissions: IsAdminRole, IsTeacherRole, IsParentRole (accounts.permissions)
Enums: Role, ApprovalStatus (accounts.models)
URL namespace for accounts: accounts; login URL name: accounts:login
Dashboard URL names: dashboard_admin:home / accounts:teacher_dashboard / accounts:parent_dashboard
base.html blocks: title, extra_css, content, extra_js
Admin moderation: dashboard_admin:moderation_queue lists Activity.status=PENDING. Member B must set
  status=PENDING when a teacher submits an activity. Admin Reject returns it to DRAFT; Remove is soft (REMOVED).
Admin create link: dashboard_admin shows a "New library activity" button that auto-links once
  activities:admin_create exists (Member B).
Category deletion is blocked while any activity (any status) uses the category.