# AMU Student Management System — Software Testing & Security Verification Report

**Phase:** Phase 11 (Security Testing & Functional Testing)  
**Date:** 2026-12-24  
**Framework:** Django 5.2.19 | Python 3.14 | PostgreSQL-first schema (tested with SQLite isolated test DB)

---

## 1. Automated Test Suite Summary

Total automated test cases executed: **48** (`38` functional + `10` security audit tests) — **ALL PASSED** (0 failures, 0 errors).

| Suite / Module | Tests | Coverage Highlights | Result |
| :--- | :---: | :--- | :---: |
| `apps.core` | 5 | Login guard, security headers, public `/health/`, typed settings, atomic sequence counter | PASS |
| `apps.accounts` | 10 | Login/logout audit trail, POST-only logout, open-redirect block, brute-force lockout, hashed single-use reset tokens, anti-enumeration, RBAC 403, self-deactivation block, remote session revocation, forced password change, append-only audit logs, idempotent `seed_rbac` | PASS |
| `apps.students` | 6 | Atomic student ID generation, disguised script upload rejection, dept/program mismatch validation, student object-level profile/photo auth (`403` IDOR block), append-only status history, archive/restore, AJAX program filter | PASS |
| `apps.academics` | 5 | Uppercase course code normalization, direct & 3-node prerequisite cycle blocking (BFS), semester activation & setting sync, duplicate offering rejection, read-only student vs registrar RBAC | PASS |
| `apps.registration` | 5 | Duplicate & cross-section enrollment prevention, prerequisite block/allow, capacity & credit-limit checks, suspended student block + authorized override, approve/drop workflow & IDOR protection | PASS |
| `apps.grading` | 3 | Instructor offering-level auth, mark bounds, full `draft → submitted → approved → published` workflow, exact Decimal GPA/CGPA math (`4.00 / 3.00 / 3.43`), post-publish revision recalculation (`3.00`), append-only grade history, student dashboard/results hiding draft grades | PASS |
| `apps.reports` (+ attendance, announcements, administration) | 4 | Attendance % & low-attendance flag, instructor auth, ReportLab PDF (`%PDF`) & openpyxl Excel (`PK`) exports, formula-injection guard, official vs unofficial vs IDOR `403` transcripts, scoped announcement dispatch & notification ownership, admin settings RBAC | PASS |
| `tests.security` | 10 | Argon2id hashing prefix, `enforce_csrf_checks=True` enforcement, stored & reflected XSS escaping, SQLi payload resilience, unauthenticated redirect sweep across 15 protected URLs, full 5-role RBAC/IDOR matrix, notification open-redirect block, cookie/header baseline, SVG & oversized photo upload rejection, Excel formula neutralization | PASS |

---

## 2. Django Production Deployment Audit (`manage.py check --deploy`)

- **Initial run** (loading local `.env` with `SECURE_SSL_REDIRECT=False`, `SESSION_COOKIE_SECURE=False`, `CSRF_COOKIE_SECURE=False`): flagged `security.W008`, `security.W012`, `security.W016` — confirming `.env` dev settings MUST be flipped to `True` in production behind TLS.
- **Hardened production run** (`SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, strong `DJANGO_SECRET_KEY`, explicit `DJANGO_ALLOWED_HOSTS`): **0 issues, 0 warnings**.

---

## 3. Backup & Recovery Drill

- Seeded an isolated temporary database with RBAC, demo colleges/departments/programs, sample students, courses, offerings, prerequisites, and the demo 4.0 grading scale.
- Exported using `dumpdata --natural-foreign --natural-primary --exclude contenttypes --exclude auth.permission --exclude sessions.session`.
- Restored into a fresh migrated database via `loaddata`.
- **Result:** `Installed 160 object(s) from 1 fixture(s)` with exit code `0`.
- **Improvement Applied:** Upgraded [views.py](file:///home/abeni/Desktop/amu-sms/apps/administration/views.py) (`backup_create_view`) to include `--natural-foreign --natural-primary` automatically for reliable cross-instance recovery.

---

## 4. Security Controls Checklist (OWASP Baseline)

- **Password Storage:** Argon2id (`argon2$argon2id$...`) primary hasher, minimum length 10 + common/numeric/similarity validators.
- **CSRF Protection:** Enabled globally (`CsrfViewMiddleware`), `HttpOnly`, `SameSite=Lax`, POST-only logout & state changes.
- **XSS Prevention:** Django auto-escaping verified on stored & reflected inputs; CSP-safe external Chart.js/helper scripts (`json_script`, no inline JS execution).
- **SQL Injection:** 100% parameterized Django ORM queries; tested with destructive SQLi strings.
- **Broken Access Control / IDOR:** Default-deny decorators/mixins + object-level ownership checks across students, photos, transcripts, gradebooks, attendance sessions, and notifications.
- **Upload Security:** Extension allowlist (`.jpg`, `.jpeg`, `.png`, `.webp`), 2 MB size cap, Pillow image re-encoding & EXIF stripping, UUID storage names, authorized streaming route with `X-Content-Type-Options: nosniff`.
- **Auditability:** Append-only `audit_logs`, `student_status_history`, and `grade_modification_history` (model-level + Django Admin enforcement).
- **Export Safety:** Excel formula-injection neutralization prefixing `'`, `nosniff` headers on downloads.

---

## 5. Known Notes & Pre-Production Recommendations

1. **PostgreSQL TLS & Env:** Ensure production `.env` sets `DJANGO_SETTINGS_MODULE=config.settings.production`, `DJANGO_DEBUG=False`, `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, and rotated strong `DB_PASSWORD` / `DJANGO_SECRET_KEY`.
2. **Official AMU Policies:** Replace all `(Demo)` defaults (grading scale, probation threshold, credit limits, ID format, attendance threshold) with official AMU Senate Legislation rules prior to live rollout.
3. **Static Assets:** In air-gapped campus LAN deployments, download Bootstrap 5, Bootstrap Icons, and Chart.js locally into `static/vendor/` and tighten the CSP `script-src`/`style-src` directives to `'self'`.
4. **Backups:** Schedule automated encrypted `pg_dump -Fc` backups off-host alongside periodic restore drills.
