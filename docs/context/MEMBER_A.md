# Member A scope
Owns: config/, accounts/, dashboard_admin/, templates/base.html, deployment.
Also owns shared files (settings.py, root urls.py, base.html, CORE.md).
Tasks: project setup, custom User with approval_status, public
registration for TEACHER and PARENT only (role ADMIN can never be chosen
in the form), pending-approval page, login that blocks users whose
approval_status is not APPROVED (with a clear message for PENDING and
REJECTED), login/logout with role-based redirect, role mixins
(accounts/permissions.py) plus DRF permission classes IsAdminRole /
IsTeacherRole / IsParentRole (no API endpoints yet), admin approval
queue (approve/reject registrations, filter by role), admin user
management, activity category management and activity moderation queue
(approve/reject/remove) as views in dashboard_admin/ that import the
Activity models from B, usage statistics page, register all models in
Django admin (admin.py), seed_demo command (demo users, classrooms,
children; loads B's activity fixture), deployment.
rest_framework and REST_FRAMEWORK are already in settings.py.
Superusers created with createsuperuser get role=ADMIN and
approval_status=APPROVED automatically.
Do not write code for children/, activities/ teacher views, assignments/,
evaluations/, or reports/ (owned by B and C).