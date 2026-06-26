#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/downinfo/app}"
VENV_DIR="${VENV_DIR:-/opt/downinfo/venv}"
BACKEND_SERVICE="${BACKEND_SERVICE:-downinfo-backend}"

cd "${APP_DIR}"

git update-index --skip-worktree backend/data/downinfo.db backend/data/schedule_config.json 2>/dev/null || true
git pull --ff-only

"${VENV_DIR}/bin/pip" install -r backend/requirements.txt

cd frontend
export PATH="${HOME}/.local/npm/bin:${PATH}"
npm config set registry "${NPM_REGISTRY:-https://registry.npmmirror.com}" >/dev/null
if ! command -v pnpm >/dev/null 2>&1; then
  npm install -g pnpm
fi
PNPM_BIN="$(command -v pnpm)"
"${PNPM_BIN}" install --frozen-lockfile
"${PNPM_BIN}" run build
cd "${APP_DIR}"

"${VENV_DIR}/bin/python" backend/database.py

sudo systemctl restart "${BACKEND_SERVICE}"
sudo systemctl reload nginx

echo "updated: ${APP_DIR}"
