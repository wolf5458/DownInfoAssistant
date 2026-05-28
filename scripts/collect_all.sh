#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
PYTHON_BIN="${PYTHON_BIN:-${APP_DIR}/.venv/bin/python}"

cd "${APP_DIR}"

echo "[collect] prices"
"${PYTHON_BIN}" backend/unified_fetcher.py fetch

echo "[collect] information"
"${PYTHON_BIN}" backend/realtime_pipeline.py --hours "${NEWS_FRESH_HOURS:-48}"

echo "[collect] done"
