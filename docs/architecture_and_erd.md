# System Architecture, ER Diagram & Schema Summary

## 1. Layered Architecture

```mermaid
flowchart TB
    Browser["Bootstrap 5 + Chart.js + Print CSS"]
    Middleware["SecurityHeadersMiddleware -> Session -> CSRF -> Auth -> Messages -> SessionSecurityMiddleware"]
    Apps["Modular Django Apps (accounts, core, academics, students, registration, instructors, grading, attendance, reports, announcements, administration)"]
    Services["Domain Services (ID generator, cycle check, registration engine, GPA/CGPA engine, PDF/Excel builder, notifications, audit logger)"]
    Storage[("PostgreSQL 15+ (primary) & Private Media Storage (storage/uploads)")]

    Browser --> Middleware --> Apps --> Services --> Storage
```

## 2. Final Entity-Relationship Overview

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : has
    ROLES ||--o{ USER_ROLES : assigned_to
    ROLES ||--o{ ROLE_PERMISSIONS : grants
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : included_in
    USERS ||--o{ PASSWORD_RESET_TOKENS : requests
    USERS ||--o{ USER_SESSIONS : maintains
    USERS ||--o{ AUDIT_LOGS : triggers
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o| STUDENTS : profile
    USERS ||--o| INSTRUCTORS : profile

    COLLEGES ||--o{ DEPARTMENTS : contains
    DEPARTMENTS ||--o{ PROGRAMS : offers
    DEPARTMENTS ||--o{ COURSES : owns
    DEPARTMENTS ||--o{ INSTRUCTORS : employs
    DEPARTMENTS ||--o{ STUDENTS : enrolls
    PROGRAMS ||--o{ PROGRAM_COURSES : defines
    COURSES ||--o{ PROGRAM_COURSES : mapped_in
    COURSES ||--o{ COURSE_PREREQUISITES : requires
    COURSES ||--o{ COURSE_PREREQUISITES : required_for

    ACADEMIC_YEARS ||--o{ SEMESTERS : contains
    SEMESTERS ||--o{ COURSE_OFFERINGS : schedules
    COURSES ||--o{ COURSE_OFFERINGS : offered_as
    INSTRUCTORS ||--o{ INSTRUCTOR_ASSIGNMENTS : teaches
    COURSE_OFFERINGS ||--o{ INSTRUCTOR_ASSIGNMENTS : staffed_by

    STUDENTS ||--o{ STUDENT_STATUS_HISTORY : logs
    STUDENTS ||--o{ COURSE_REGISTRATIONS : enrolls
    COURSE_OFFERINGS ||--o{ COURSE_REGISTRATIONS : contains
    SEMESTERS ||--o{ COURSE_REGISTRATIONS : term

    COURSE_OFFERINGS ||--o{ ASSESSMENTS : defines
    ASSESSMENTS ||--o{ ASSESSMENT_SCORES : scored
    COURSE_REGISTRATIONS ||--o{ ASSESSMENT_SCORES : earns
    GRADING_SCALES ||--o{ GRADING_SCALE_ENTRIES : entries
    COURSE_REGISTRATIONS ||--o| GRADES : yields
    GRADING_SCALES ||--o{ GRADES : pinned_scale
    GRADES ||--o{ GRADE_MODIFICATION_HISTORY : audited_in
    STUDENTS ||--o{ STUDENT_SEMESTER_SUMMARIES : summarizes
    SEMESTERS ||--o{ STUDENT_SEMESTER_SUMMARIES : period

    COURSE_OFFERINGS ||--o{ ATTENDANCE_SESSIONS : conducts
    ATTENDANCE_SESSIONS ||--o{ ATTENDANCE_RECORDS : records
    COURSE_REGISTRATIONS ||--o{ ATTENDANCE_RECORDS : marks
    USERS ||--o{ ANNOUNCEMENTS : publishes
```

## 3. URL Route Map

| Prefix | App | Purpose |
| :--- | :--- | :--- |
| `/` & `/health/` | `apps.core` | Role-specific dashboard & public health JSON |
| `/auth/` | `apps.accounts` | Login, logout, password reset/change, profile, sessions, users, roles, audit logs |
| `/students/` | `apps.students` | Directory, registration, profile, edit, status history, archive/restore, private photo stream, AJAX programs |
| `/academics/` | `apps.academics` | Colleges, departments, programs, calendar, courses, prerequisites, curriculum, offerings |
| `/registration/` | `apps.registration` | Self-registration portal, drop, approval/rejection queue, override enrollment |
| `/instructors/` | `apps.instructors` | Instructor directory, registration, teaching assignments, my courses |
| `/grading/` | `apps.grading` | Gradebooks, assessments, marks, calculate/submit/approve/publish, revisions, scales, history, student results |
| `/attendance/` | `apps.attendance` | Offering attendance matrices, session creation/marking, student attendance summary |
| `/reports/` | `apps.reports` | Student, department, registration, semester results, attendance reports (HTML/PDF/XLSX) & transcripts |
| `/announcements/` | `apps.announcements` | Scoped announcements feed, publisher, archive, notification inbox |
| `/admin-settings/` | `apps.administration` | Configurable system settings editor & logical JSON backups |
| `/django-admin/` | Django Admin | Low-level administrative fallback (append-only tables protected read-only) |

## 4. Key Integrity Invariants

- `UNIQUE(student, course_offering)` on `course_registrations` + transactional row lock (`select_for_update`) prevents duplicates and over-enrollment.
- `UNIQUE(course, semester, section_code)` on `course_offerings`.
- `CHECK (course_id <> prerequisite_course_id)` + BFS cycle check on `course_prerequisites`.
- `PROTECT` / `RESTRICT` foreign keys preserve academic transcripts and history against accidental cascading deletes.
- Append-only enforcement on `audit_logs`, `student_status_history`, and `grade_modification_history`.
- `grades.grading_scale` pins the exact grading scale version used for historical GPA stability.
