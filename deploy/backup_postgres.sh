#!/usr/bin/env bash
# Automated PostgreSQL custom-format backup script with retention pruning.
# Example cron (daily at 02:00): 0 2 * * * /opt/amu-sms/deploy/backup_postgres.sh
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/amu-sms}"
BACKUP_DIR="${BACKUP_DIR:-${APP_DIR}/database/backups}"
DB_NAME="${DB_NAME:-amu_sms}"
DB_USER="${DB_USER:-amu_sms_user}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"

mkdir -p "${BACKUP_DIR}"
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT_FILE="${BACKUP_DIR}/${DB_NAME}_${STAMP}.dump"

echo "[$(date -Is)] Starting PostgreSQL backup -> ${OUT_FILE}"
pg_dump -U "${DB_USER}" -h "${DB_HOST:-127.0.0.1}" -Fc "${DB_NAME}" > "${OUT_FILE}"
chmod 600 "${OUT_FILE}"

# Prune backups older than RETENTION_DAYS
find "${BACKUP_DIR}" -name "${DB_NAME}_*.dump" -type f -mtime +"${RETENTION_DAYS}" -delete
echo "[$(date -Is)] Backup completed successfully."
