#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/downinfo/app}"
BACKUP_DIR="${BACKUP_DIR:-/opt/downinfo/backups}"
STAMP="$(date +%Y%m%d-%H%M%S)"
TARGET_DIR="${BACKUP_DIR}/${STAMP}"

mkdir -p "${TARGET_DIR}"

if [ -f "${APP_DIR}/backend/data/downinfo.db" ]; then
  cp "${APP_DIR}/backend/data/downinfo.db" "${TARGET_DIR}/downinfo.db"
fi

if [ -f "${APP_DIR}/.env" ]; then
  cp "${APP_DIR}/.env" "${TARGET_DIR}/.env"
fi

if [ -d "${APP_DIR}/backend/data/reports" ]; then
  cp -R "${APP_DIR}/backend/data/reports" "${TARGET_DIR}/reports"
fi

find "${BACKUP_DIR}" -mindepth 1 -maxdepth 1 -type d -mtime +30 -print -exec rm -rf {} \;

echo "backup created: ${TARGET_DIR}"
