# AMU Student Management System (AMU SMS)

A secure, modular, responsive web-based **Student Management System** built for **Arba Minch University (AMU), Ethiopia** using **Django 5.2**, **PostgreSQL**, **Bootstrap 5**, **Chart.js**, **ReportLab (PDF)**, and **openpyxl (Excel)**.

> **Policy & Data Notice:** No official AMU academic regulations, grading scales, credit limits, student ID formats, or real student records are hardcoded. All policy-dependent rules are stored in configurable database tables (`academic_settings`, `grading_scales`) with clearly labeled **(Demo)** presets until official Senate Legislation values are supplied.

---

## Core Modules

1. **Authentication & RBAC (`apps.accounts`):** Argon2id hashing, username/email login, brute-force lockout, single-use hashed password resets, forced first-login password change, tracked/revocable sessions, scoped multi-role RBAC (5 roles, 24 permissions), and append-only audit logs.
2. **Student Management (`apps.students`):** Atomic unique ID generation, validated/EXIF-stripped private photo uploads served via authorized route, department/program validation, searchable/filterable/sortable directory, soft-delete archive/restore, and append-only academic status history.
3. **Academic Structure (`apps.academics`):** Colleges, departments, programs, academic years, semesters (with one-click activation), course catalog, curriculum mapping, prerequisite/corequisite graph with BFS cycle prevention, and semester course offerings.
4. **Course Registration (`apps.registration`):** Transactional self-registration validating student status, offering status, duplicates, cross-section duplicates, seat capacity (`select_for_update`), prerequisites/corequisites, and configurable credit limits; approval/rejection/drop queue and audited overrides.
5. **Instructors & Teaching (`apps.instructors`):** Instructor registration with atomic employee IDs and section-level teaching assignments (`lead`, `co_instructor`, `lab_assistant`).
6. **Grades & Examinations (`apps.grading`):** Configurable versioned grading scales, weighted assessments (must sum to 100%), mark entry bounds checking, `draft → submitted → approved → published → locked` workflow, automatic Decimal GPA/CGPA calculation, special marks (`I`/`NG`/`W`), authorized post-publish revisions, and immutable `grade_modification_history`.
7. **Student Dashboard & Results (`apps.core`, `apps.grading`):** Personalized student portal showing profile, active courses, attendance summary, published grades only (drafts strictly hidden), and CSP-safe Chart.js GPA/CGPA progression chart.
8. **Attendance (`apps.attendance`):** Session creation/marking (`present`/`absent`/`late`/`excused`), course matrices, exact percentages, and configurable low-attendance flags.
9. **Reports & Transcripts (`apps.reports`):** Live DB-backed Student, Department, Registration, Semester Results, and Attendance reports exported as **HTML Print**, **PDF (ReportLab)**, and **Excel (openpyxl with formula-injection protection)**, plus official/unofficial academic transcripts.
10. **Announcements & Notifications (`apps.announcements`):** Scoped announcements (`all`, `role`, `college`, `department`, `program`, `course_offering`), automated alerts on grade publication and registration decisions, unread badge, and personal inbox.
11. **System Administration (`apps.administration`):** Live configurable settings editor (flips `is_demo_default` when saved), logical JSON backups (`dumpdata --natural-foreign --natural-primary`), and PostgreSQL backup/restore instructions.

---

## Quick Start (Local Development)

```bash
cp .env.example .env
# Edit DJANGO_SECRET_KEY and DB_PASSWORD in .env

python3 manage.py migrate
python3 manage.py seed_rbac --with-demo-users
python3 manage.py seed_students_demo --with-students
python3 manage.py seed_academics_demo
python3 manage.py seed_grading_demo
python3 manage.py createsuperuser
python3 manage.py runserver
```

Visit `http://127.0.0.1:8000/`. (Quick offline preview without PostgreSQL: prefix commands with `DB_ENGINE=sqlite`.)

---

## Running Tests

```bash
DB_ENGINE=sqlite python3 manage.py test \
  apps.core apps.accounts apps.students apps.academics \
  apps.registration apps.grading apps.reports tests.security
```

All **48** automated tests (38 functional + 10 OWASP security baseline) pass.

---

## Documentation Index

- [Installation & Deployment Guide](docs/installation_guide.md)
- [Role-Based User Manual](docs/user_manual.md)
- [System Architecture, ERD & Schema](docs/architecture_and_erd.md)
- [Software Testing & Security Report](docs/test_report.md)
- Deployment templates: [`deploy/nginx_amu_sms.conf`](deploy/nginx_amu_sms.conf), [`deploy/amu_sms.service`](deploy/amu_sms.service), [`deploy/backup_postgres.sh`](deploy/backup_postgres.sh), [`Dockerfile`](Dockerfile), [`docker-compose.yml`](docker-compose.yml)
