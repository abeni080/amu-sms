#!/usr/bin/env bash
# Render build script for AMU Student Management System
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py seed_rbac
