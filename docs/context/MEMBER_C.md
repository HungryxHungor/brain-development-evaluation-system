# Member C scope
Owns: evaluations/, reports/, parent portal views.
Tasks: teacher "today's assignments" page (list by child, Evaluate
button), evaluation form per assignment (JS stopwatch for time taken;
only the classroom's teacher may submit; one per assignment), parent
dashboard (own child only: daily activities, performance, teacher
observations, objectives, home activities), progress report page with
Chart.js, professional PDF export (test WeasyPrint install on day one;
fall back to xhtml2pdf; charts for PDF via matplotlib images; include
header, summary, category table, observations, page numbers, and the
non-clinical disclaimer), teacher progress view, demo evaluations for
the seed data.
Depends on: DailyAssignment, Child (from B), role mixins (from A).
Services to write: get_child_progress(child, start, end) returning
per-category averages, score trend, completion rate.
Until B's screens exist, create test data through Django admin.