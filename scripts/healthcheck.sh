#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"

curl -fsS "${BASE_URL}/api/health" >/dev/null
curl -fsS "${BASE_URL}/api/prices/latest" >/dev/null
curl -fsS "${BASE_URL}/api/market/overview" >/dev/null
curl -fsS "${BASE_URL}/api/information/health?hours=${NEWS_FRESH_HOURS:-48}" | python3 -c 'import json,sys; data=json.load(sys.stdin); sys.exit(0 if data.get("ok") else 2)'

echo "healthcheck ok: ${BASE_URL}"
