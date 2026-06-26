#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"
AUTH_HEADER=()

if [[ -n "${SITE_ACCESS_KEY:-}" ]]; then
  AUTH_PAYLOAD="$(
    SITE_ACCESS_KEY="${SITE_ACCESS_KEY}" python3 -c 'import json,os; print(json.dumps({"accessKey": os.environ["SITE_ACCESS_KEY"]}, ensure_ascii=False))'
  )"
  TOKEN="$(
    curl -fsS -X POST "${BASE_URL}/api/site-auth/login" \
      -H 'Content-Type: application/json' \
      -d "${AUTH_PAYLOAD}" |
      python3 -c 'import json,sys; print(json.load(sys.stdin).get("token",""))'
  )"
  AUTH_HEADER=(-H "X-Site-Access-Token: ${TOKEN}")
fi

curl -fsS "${BASE_URL}/api/health" >/dev/null
curl -fsS "${AUTH_HEADER[@]}" "${BASE_URL}/api/prices/latest" >/dev/null
curl -fsS "${AUTH_HEADER[@]}" "${BASE_URL}/api/market/overview" >/dev/null
curl -fsS "${AUTH_HEADER[@]}" "${BASE_URL}/api/information/health?hours=${NEWS_FRESH_HOURS:-48}" | python3 -c 'import json,sys; data=json.load(sys.stdin); sys.exit(0 if data.get("ok") else 2)'

echo "healthcheck ok: ${BASE_URL}"
