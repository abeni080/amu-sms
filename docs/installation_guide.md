# Installation & Configuration Guide

## 1. Prerequisites

- Linux (Kali / Ubuntu / Debian recommended)
- Python 3.12+ (tested on Python 3.14)
- PostgreSQL 15+ (tested on PostgreSQL 18)
- System libraries for Pillow and WeasyPrint (`libpq-dev`, `libcairo2`, `libpango-1.0-0`, `libgdk-pixbuf-2.0-0`)
- Optional: Docker & Docker Compose v2

---

## 2. Local Setup on Kali Linux / Ubuntu / Debian (PostgreSQL)

### Step 1: Start PostgreSQL and Create Database

```bash
sudo systemctl start postgresql
sudo -u postgres psql
```

Run inside `psql` (one line at a time):

```sql
CREATE DATABASE amu_sms;
CREATE USER amu_sms_user WITH PASSWORD 'ReplaceWithStrongPassword!';
ALTER ROLE amu_sms_user SET client_encoding TO 'utf8';
ALTER ROLE amu_sms_user SET default_transaction_isolation TO 'read committed';
ALTER ROLE amu_sms_user SET timezone TO 'Africa/Addis_Ababa';
GRANT ALL PRIVILEGES ON DATABASE amu_sms TO amu_sms_user;
\c amu_sms
GRANT ALL ON SCHEMA public TO amu_sms_user;
\q
```

### Step 2: Configure Environment Variables

```bash
cd /home/abeni/Desktop/amu-sms
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(50))"
```

Edit `.env` and set:
- `DJANGO_SECRET_KEY` = generated secret key
- `DB_NAME=amu_sms`
- `DB_USER=amu_sms_user`
- `DB_PASSWORD` = matching password from Step 1

### Step 3: Migrate & Seed Demonstration Data

```bash
python3 manage.py migrate
python3 manage.py createsuperuser
python3 manage.py seed_rbac --with-demo-users
python3 manage.py seed_students_demo --with-students
python3 manage.py seed_academics_demo
python3 manage.py seed_grading_demo
```

> **Tip:** `seed_rbac --with-demo-users` prints unique randomly generated passwords for `demo_registrar`, `demo_depthead`, `demo_instructor`, and `demo_student` once. Use `python3 manage.py changepassword <username>` anytime to reset one.

### Step 4: Run the Development Server

```bash
python3 manage.py runserver
```

Verify:
- Dashboard / Login: `http://127.0.0.1:8000/`
- Health endpoint (JSON): `http://127.0.0.1:8000/health/`

---

## 3. Docker Compose Setup

```bash
cp .env.example .env
# Set DJANGO_SECRET_KEY and DB_PASSWORD in .env
docker compose up --build
```

---

## 4. Production Deployment Checklist

1. Set environment in `.env`:
   - `DJANGO_SETTINGS_MODULE=config.settings.production`
   - `DJANGO_DEBUG=False`
   - `DJANGO_ALLOWED_HOSTS=sms.your-domain.edu.et`
   - `CSRF_TRUSTED_ORIGINS=https://sms.your-domain.edu.et`
   - `SECURE_SSL_REDIRECT=True`
   - `SESSION_COOKIE_SECURE=True`
   - `CSRF_COOKIE_SECURE=True`
   - Configure real SMTP (`EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`) for password resets.
2. Collect static assets: `python3 manage.py collectstatic --noinput`.
3. Validate deployment security: `python3 manage.py check --deploy` (expect 0 issues).
4. Install [`deploy/amu_sms.service`](../deploy/amu_sms.service) and [`deploy/nginx_amu_sms.conf`](../deploy/nginx_amu_sms.conf).
5. Schedule [`deploy/backup_postgres.sh`](../deploy/backup_postgres.sh) via cron and verify off-host restore regularly.
6. Replace all `(Demo)` settings and grading scales via `/admin-settings/settings/` and `/grading/scales/` with official AMU Senate Legislation rules.

### PostgreSQL Restore Command

```bash
pg_restore -U amu_sms_user -h 127.0.0.1 -d amu_sms --clean --if-exists backup.dump
```

### Logical JSON Restore Command

```bash
python3 manage.py loaddata database/backups/amu_sms_backup_YYYYMMDD_HHMMSS.json
```
