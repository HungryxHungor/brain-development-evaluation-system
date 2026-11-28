# Member B scope
Owns: children/, activities/, assignments/.
Tasks: Classroom and Child CRUD (teachers manage their own classroom's
children; admin can manage all; the child form includes the parent
field), admin activity create/edit (library activities, status
APPROVED), teacher activity library (search by keyword, filter by
category and age), teacher "create my activity" form (status PENDING),
assign 2-3 activities per child per day with the age rule from CORE.md
(logic in assignments/services.py), fixture of 30-40 activities with
categories (10-12 per age group).
Depends on: accounts.User and role mixins (from A). Import, don't rewrite.
Provides to C: DailyAssignment model and service
get_assignments_for_child(child, date_range).
Provides to A: fixture file for the seed_demo command.