# ERD

```mermaid
erDiagram
    USER ||--o{ CLASSROOM : teaches
    CLASSROOM ||--o{ CHILD : enrolls
    USER ||--o{ CHILD : "is parent of"
    ACTIVITY_CATEGORY ||--o{ ACTIVITY : groups
    USER |o--o{ ACTIVITY : creates
    CHILD ||--o{ DAILY_ASSIGNMENT : receives
    ACTIVITY ||--o{ DAILY_ASSIGNMENT : "assigned as"
    USER ||--o{ DAILY_ASSIGNMENT : assigns
    DAILY_ASSIGNMENT ||--o| EVALUATION : "evaluated by"

    USER {
        int id PK
        string username
        string password
        string role "ADMIN, TEACHER, PARENT"
        string full_name
        string approval_status "PENDING, APPROVED, REJECTED"
        text registration_note "optional"
    }
    CLASSROOM {
        int id PK
        string name
        int age_group "3, 4, 5"
        int teacher_id FK
    }
    CHILD {
        int id PK
        string full_name
        date date_of_birth
        int classroom_id FK
        int parent_id FK
    }
    ACTIVITY_CATEGORY {
        int id PK
        string name
    }
    ACTIVITY {
        int id PK
        string title
        text description
        text instructions
        text materials
        text objective
        int category_id FK
        int age_group "3, 4, 5"
        string difficulty
        int est_minutes
        string source_type "LIBRARY, TEACHER, INTERNET"
        string reference_url "nullable"
        int created_by FK "nullable"
        string status "DRAFT, PENDING, APPROVED, REMOVED"
    }
    DAILY_ASSIGNMENT {
        int id PK
        int child_id FK
        int activity_id FK
        date date
        int assigned_by FK
    }
    EVALUATION {
        int id PK
        int assignment_id FK "unique"
        int score "0 to 10"
        int time_taken_sec
        int attempts "at least 1"
        string completion_status
        text observations
        text developmental_objective
        text suggestions
        text home_activity
        datetime evaluated_at
    }
```