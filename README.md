# Brain Development Evaluation System

## Setup
1. git clone <repo-link>
2. python -m venv venv  (then activate it)
3. pip install -r requirements.txt
4. python manage.py migrate
5. python manage.py runserver

The progress-report PDF header uses `REPORT_SCHOOL_NAME` from `config/settings.py`.
Set it to your school's name before deployment.

## Branches
main = stable, develop = integration, feature/<name> = your work.
Never push directly to main or develop; use pull requests.