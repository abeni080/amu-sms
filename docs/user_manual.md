# User Manual — AMU Student Management System

This guide describes the primary workflows available to each of the five system roles.

---

## Common Account Features (All Roles)

- **Sign In:** Go to `/auth/login/` with your username or email and password. After repeated failed attempts (default: 5), accounts temporarily lock for 15 minutes.
- **First-Login Password Change:** Newly registered students/instructors are automatically redirected to `/auth/change-password/` to replace their temporary password.
- **Forgot Password:** Click **Forgot password?** on the login screen (`/auth/password-reset/`) to receive a single-use expiring reset link.
- **Profile & Active Sessions:** Visit `/auth/profile/` to update your name/phone, inspect active devices, or revoke old sessions.
- **Announcements & Notifications:** Use the bell icon in the topbar (`/announcements/notifications/`) and `/announcements/` to read notices and mark alerts read.
- **Sign Out:** Open the top-right user menu and click **Sign Out** (protected POST action).

---

## 1. Super Administrator

- **Users & Access (`/auth/users/`):** Create, edit, filter, unlock, and activate/deactivate accounts. Deactivating a user revokes all active sessions immediately.
- **Roles & Permissions (`/auth/roles/`):** View and adjust the permission matrix for each role (`super_admin`, `registrar`, `department_head`, `instructor`, `student`).
- **System Settings (`/admin-settings/settings/`):** Update institutional branding, student ID template, credit limits, GPA probation threshold, login lockout thresholds, and minimum attendance %.
- **Database Backups (`/admin-settings/backups/`):** Generate logical JSON backups and review PostgreSQL `pg_dump` commands.
- **Audit Logs (`/auth/audit-logs/`):** Inspect the immutable trail of logins, role edits, registrations, grade changes, and configuration updates.

---

## 2. Registrar

- **Student Management (`/students/`):** Register new students (auto-generates unique Student ID and temporary password shown once), upload passport photos, edit records, update academic status (`active`, `probation`, `suspended`, `withdrawn`, `dismissed`, `graduated`), and archive/restore records.
- **Academic Structure (`/academics/`):** Manage colleges, departments, programs, academic years, semesters (click **Set Active** to switch active term), course catalog, prerequisites (cycle-protected), curriculum mapping, and semester offerings.
- **Instructors (`/instructors/`):** Register instructors and assign them to course offerings.
- **Registration Approvals (`/registration/manage/`):** Approve/reject pending student registrations or grant **Override Enroll** with a mandatory audited reason.
- **Grade Publishing (`/grading/`):** Approve submitted grades, click **Publish Approved** to lock results and notify students, and perform authorized post-publish revisions (mandatory reason logged in immutable history).
- **Reports & Official Transcripts (`/reports/`):** Export Student, Department, Registration, Semester Results, Attendance reports (Print / PDF / Excel), and generate **Official Academic Transcripts**.
- **Announcements (`/announcements/`):** Publish targeted notices to all users, roles, colleges, departments, programs, or course sections.

---

## 3. Department Head

- View students and academic catalog for oversight (`/students/`, `/academics/`).
- Register/assign instructors to department offerings (`/instructors/`).
- Review and approve/reject course registrations (`/registration/manage/`).
- Review and approve instructor-submitted course grades (`/grading/`).
- Monitor course attendance and generate department/course reports (`/attendance/`, `/reports/`).
- Publish targeted announcements (`/announcements/`).

---

## 4. Instructor / Lecturer

- **My Teaching (`/instructors/my-courses/`):** Open assigned course offerings directly. (Access to unassigned sections is denied with `403`.)
- **Assessments & Mark Entry (`/grading/`):**
  1. Add weighted assessments (assignments, quizzes, midterms, finals, labs, projects) totaling **100.00%**.
  2. Enter marks (validated `0 <= score <= max_score`) and click **Save Marks**.
  3. Click **Calculate Grades** to compute totals/letters/grade points using the active grading scale.
  4. Click **Submit for Review** to send grades to Department Head / Registrar.
- **Attendance (`/attendance/`):** Create lecture/lab/tutorial sessions, mark students (`present`, `absent`, `late`, `excused`), and monitor automatic attendance percentages and low-attendance flags.
- **Announcements:** Post course notices to enrolled students.

---

## 5. Student

- **Dashboard (`/`):** View profile summary, student ID, current registered courses, credit count, average attendance %, latest term GPA, cumulative CGPA, Chart.js GPA progression graph, recent published results, and announcements.
- **Course Registration (`/registration/my/`):** Monitor the credit-load bar, browse available offerings with real-time eligibility checks (prerequisites, capacity, credit limits), submit registrations, and drop eligible courses.
- **My Results (`/grading/my-results/`):** View semester-by-semester **published** grades only (draft/submitted grades remain hidden until officially published).
- **My Attendance (`/attendance/my/`):** Track attendance percentages per course and spot low-attendance warnings.
- **Unofficial Transcript (`/reports/`):** View, print, or download your own PDF **Unofficial Student Copy**.
