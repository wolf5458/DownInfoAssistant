#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/downinfo/app}"
VENV_DIR="${VENV_DIR:-/opt/downinfo/venv}"
BACKEND_SERVICE="${BACKEND_SERVICE:-downinfo-backend}"

cd "${APP_DIR}"

git pull --ff-only

"${VENV_DIR}/bin/pip" install -r backend/requirements.txt

cd frontend
npm ci
npm run build
cd "${APP_DIR}"

"${VENV_DIR}/bin/python" backend/database.py

sudo systemctl restart "${BACKEND_SERVICE}"
sudo systemctl reload nginx

echo "updated: ${APP_DIR}"

