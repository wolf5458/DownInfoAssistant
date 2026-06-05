#!/usr/bin/env python3
"""DownInfoAssistant 端到端测试脚本"""

import requests
import json
import time
from datetime import datetime
import os
import sys
from uuid import uuid4

BASE = os.getenv("DOWNINFO_E2E_BASE", "http://localhost:8000")
results = []

def check(name, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    results.append((name, status, detail))
    icon = "✓" if condition else "✗"
    print(f"  {icon} {name}: {status} {detail}")
    return condition

def api(method, path, **kwargs):
    return requests.request(method, f"{BASE}{path}", timeout=15, **kwargs)

# ── Phase 1: Public API ──
print("\n═══ Phase 1: 公开 API ═══")

r = api("GET", "/")
check("Root endpoint", r.status_code == 200, f"v{r.json().get('version','?')}")
endpoints = r.json().get("endpoints", [])

r = api("GET", "/api/prices/latest")
check("GET /api/prices/latest", r.status_code == 200, f"date={r.json().get('date','?')}")

r = api("GET", "/api/prices/trend?sku=FB-WG-90")
check("GET /api/prices/trend", r.status_code == 200, f"entries={len(r.json())}")

r = api("GET", "/api/news")
check("GET /api/news", r.status_code == 200, f"count={len(r.json())}")

r = api("GET", "/api/knowledge")
check("GET /api/knowledge", r.status_code == 200, f"count={len(r.json())}")

# ── Phase 2: Admin Auth ──
print("\n═══ Phase 2: 管理后台认证 ═══")

r = api("POST", "/api/admin/login", json={"password": "admin123"})
check("POST /api/admin/login (correct)", r.status_code == 200, f"token={'yes' if r.json().get('token') else 'no'}")
token = r.json().get("token", "")

r = api("POST", "/api/admin/login", json={"password": "wrong"})
check("POST /api/admin/login (wrong)", r.status_code != 200, "rejected")

r = api("GET", "/api/admin/status", headers={"Authorization": f"Bearer {token}"})
check("GET /api/admin/status", r.status_code == 200, str(r.json()))

# ── Phase 3: Admin Sources ──
print("\n═══ Phase 3: 信息源管理 ═══")

r = api("GET", "/api/admin/sources?status=all", headers={"Authorization": f"Bearer {token}"})
check("GET /api/admin/sources", r.status_code == 200, f"total={r.json().get('total',0)}")
sources = r.json().get("sources", [])
check("Sources include managed statuses", all(s.get("status") in ("active", "pending", "paused", "rejected", "disabled") for s in sources), "read-only check")
check("Sources include wechat entries", any(str(s.get("url", "")).startswith("wechat://") for s in sources), "wechat source visible")

# ── Phase 4: Admin Knowledge CRUD ──
print("\n═══ Phase 4: 知识库 CRUD ═══")

r = api("GET", "/api/admin/knowledge", headers={"Authorization": f"Bearer {token}"})
check("GET /api/admin/knowledge (list)", r.status_code == 200, f"count={len(r.json())}")

run_tag = f"basic-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:8]}"
created_ids = []

r = api("POST", "/api/admin/knowledge",
        json={"title": f"E2E-{run_tag}-测试", "content": "端到端测试内容", "category": "原料知识", "tags": "测试"},
        headers={"Authorization": f"Bearer {token}"})
check("POST /api/admin/knowledge (create)", r.status_code == 200, r.text[:80])
new_id = r.json().get("id")
if new_id:
    created_ids.append(new_id)

if new_id:
    r = api("PUT", f"/api/admin/knowledge/{new_id}",
            json={"title": "E2E测试-已更新", "content": "更新后的内容"},
            headers={"Authorization": f"Bearer {token}"})
    check(f"PUT /api/admin/knowledge/{new_id} (update)", r.status_code == 200, r.text[:50])

    r = api("DELETE", f"/api/admin/knowledge/{new_id}",
            headers={"Authorization": f"Bearer {token}"})
    check(f"DELETE /api/admin/knowledge/{new_id} (delete)", r.status_code == 200, r.text[:50])
    created_ids.remove(new_id)

r = api("POST", "/api/admin/knowledge/batch-import",
        json={"items": [
            {"title": f"E2E-{run_tag}-批量A", "content": "内容A", "category": "质量标准"},
            {"title": f"E2E-{run_tag}-批量B", "content": "内容B", "category": "采购指南"},
        ]},
        headers={"Authorization": f"Bearer {token}"})
check("POST /api/admin/knowledge/batch-import", r.status_code == 200, r.text[:100])

r = api("GET", "/api/admin/knowledge", headers={"Authorization": f"Bearer {token}"})
for item in r.json():
    if str(item.get("title", "")).startswith(f"E2E-{run_tag}-"):
        created_ids.append(item["id"])
for kid in sorted(set(created_ids)):
    r = api("DELETE", f"/api/admin/knowledge/{kid}",
            headers={"Authorization": f"Bearer {token}"})
    check(f"DELETE /api/admin/knowledge/{kid} (cleanup)", r.status_code == 200, r.text[:50])

# ── Phase 5: Admin Config ──
print("\n═══ Phase 5: 系统设置 ═══")

r = api("GET", "/api/admin/config", headers={"Authorization": f"Bearer {token}"})
check("GET /api/admin/config", r.status_code == 200, f"groups={len(r.json().get('groups',{}))}")

# ── Phase 6: Background Tasks & Scheduler ──
print("\n═══ Phase 6: 后台任务与调度配置 ═══")

r = api("GET", "/api/admin/tasks?limit=3", headers={"Authorization": f"Bearer {token}"})
check("GET /api/admin/tasks", r.status_code == 200 and isinstance(r.json().get("tasks"), list), f"count={len(r.json().get('tasks', [])) if r.status_code == 200 else '?'}")

r = api("GET", "/api/admin/collect/schedule", headers={"Authorization": f"Bearer {token}"})
schedule = r.json() if r.status_code == 200 else {}
schedule_sources = {s.get("key") for s in schedule.get("sources", [])}
check("GET /api/admin/collect/schedule", r.status_code == 200, f"sources={len(schedule_sources)}")
check("Schedule includes high-value sources", {"golddown", "knowledge_wechat"}.issubset(schedule_sources), str(sorted(schedule_sources)))

r = api("POST", "/api/admin/collect/schedule",
        json={"enabled": True, "sources": {"cn_down": {"enabled": True, "cron": "bad cron", "description": "invalid"}}},
        headers={"Authorization": f"Bearer {token}"})
check("Invalid cron rejected", r.status_code == 400, r.text[:80])

# ── Phase 7: Unauthorized Access ──
print("\n═══ Phase 7: 未授权访问防护 ═══")

r = api("GET", "/api/admin/sources?status=all")
check("Admin sources without token", r.status_code == 401, "blocked")

r = api("GET", "/api/admin/knowledge")
check("Admin knowledge without token", r.status_code == 401, "blocked")

r = api("POST", "/api/admin/knowledge", json={"title":"x"}, headers={"Authorization": "Bearer fake"})
check("Admin create with fake token", r.status_code == 401, "blocked")

# ── Summary ──
print("\n═══ 测试结果汇总 ═══")
passed = sum(1 for _, s, _ in results if s == "PASS")
failed = sum(1 for _, s, _ in results if s == "FAIL")
print(f"  总计: {len(results)} | 通过: {passed} | 失败: {failed}")
if failed > 0:
    print("\n  失败项:")
    for name, status, detail in results:
        if status == "FAIL":
            print(f"    ✗ {name}: {detail}")
    sys.exit(1)
else:
    print("\n  🎉 全部通过!")
    sys.exit(0)
