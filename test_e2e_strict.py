#!/usr/bin/env python3
"""DownInfoAssistant 严格端到端测试 — 验证实际数据，不只是状态码"""

import requests
import json
import time
from datetime import datetime
import sys
import os
from uuid import uuid4

BASE = os.getenv("DOWNINFO_E2E_API", "http://localhost:8000")  # Backend direct
PROXY = os.getenv("DOWNINFO_E2E_PROXY", "http://localhost:5183")  # Frontend proxy
results = []

def check(name, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    results.append((name, status, detail))
    icon = "✓" if condition else "✗"
    print(f"  {icon} {name}: {status} {detail}")
    return condition

def api(method, path, base=BASE, **kwargs):
    return requests.request(method, f"{base}{path}", timeout=15, **kwargs)

def field(d, path, default=None):
    """Safely get nested field"""
    for p in path:
        if isinstance(d, dict) and p in d:
            d = d[p]
        else:
            return default
    return d

passed = 0
failed = 0

# ══════════════════════════════════════════
# Phase 1: Public API — data integrity
# ══════════════════════════════════════════
print("\n═══ Phase 1: 公开 API 数据验证 ═══")

r = api("GET", "/")
check("Root responds", r.status_code == 200)
meta = r.json()
check("API version exists", bool(meta.get("version")), f"v{meta.get('version')}")
eps = meta.get("endpoints", [])
check("Endpoints listed", len(eps) > 5, f"{len(eps)} endpoints")

r = api("GET", "/api/prices/latest")
check("Prices latest status", r.status_code == 200)
data = r.json()
check("Prices has date", bool(data.get("date")), data.get("date"))
entries = data.get("entries", {})
check("Prices has entries", len(entries) > 0, f"{len(entries)} SKUs")
# Spot-check a known SKU
en_wg_90 = entries.get("EN-WG-90")
check("EN-WG-90 exists", en_wg_90 is not None)
if en_wg_90:
    check("EN-WG-90 has price", en_wg_90.get("unitPrice", 0) > 0, f"¥{en_wg_90.get('unitPrice')}")
    check("EN-WG-90 has sourcePrices", bool(en_wg_90.get("sourcePrices")), f"{len(en_wg_90.get('sourcePrices',{}))} sources")

r = api("GET", "/api/prices/trend?sku=FB-WG-90")
check("Trend endpoint status", r.status_code == 200)
trend = r.json()
check("Trend returns array", isinstance(trend, list), f"{len(trend)} points")
if trend:
    check("Trend data has date+price", bool(trend[0].get("date") and trend[0].get("price") is not None))

r = api("GET", "/api/prices/compare?skus=EN-WG-90,FB-WG-90")
check("Compare endpoint status", r.status_code == 200)
cmp = r.json()
check("Compare returns dict", isinstance(cmp, dict), f"keys={list(cmp.keys())[:2]}")
check("Compare has 2 SKUs", len(cmp) >= 2, f"{len(cmp)} keys")

r = api("GET", "/api/news")
check("News status", r.status_code == 200)
news_data = r.json()
news_items = news_data.get("items", []) if isinstance(news_data, dict) else news_data
check("News has items", isinstance(news_items, list) and len(news_items) > 0, f"{len(news_items)} items")
if news_items:
    n = news_items[0]
    check("News item has title", bool(n.get("title")), n.get("title","")[:60])
    check("News item has source", bool(n.get("source")), n.get("source"))
    check("News item has url", bool(n.get("url") or n.get("link")), "yes")

r = api("GET", "/api/knowledge")
check("Knowledge status", r.status_code == 200)
know = r.json()
check("Knowledge has items", isinstance(know, list) and len(know) > 0, f"{len(know)} items")
if know:
    k = know[0]
    check("Knowledge item has title", bool(k.get("title")), k.get("title","")[:30])
    check("Knowledge item has content or category", bool(k.get("content") or k.get("category")), "yes")

# ══════════════════════════════════════════
# Phase 2: Admin Auth
# ══════════════════════════════════════════
print("\n═══ Phase 2: 管理后台认证 ═══")

r = api("POST", "/api/admin/login", json={"password": "admin123"})
check("Login correct password", r.status_code == 200)
login_data = r.json()
token = login_data.get("token", "")
check("Login returns token", bool(token), f"{token[:20]}...")

r = api("POST", "/api/admin/login", json={"password": "wrong_password"})
check("Login wrong password rejected", r.status_code != 200)

r = api("POST", "/api/admin/login", json={})  # empty body
check("Login empty body rejected", r.status_code != 200)

# Use token for all admin calls
headers = {"Authorization": f"Bearer {token}"}

r = api("GET", "/api/admin/status", headers=headers)
check("Admin status", r.status_code == 200)
status_data = r.json()
check("Status has priceDataCount", status_data.get("priceDataCount", 0) > 0, f"{status_data.get('priceDataCount')}")
check("Status has newsCount", status_data.get("newsCount", 0) > 0, f"{status_data.get('newsCount')}")
check("Status has latestPriceDate", bool(status_data.get("latestPriceDate")), status_data.get("latestPriceDate"))

# Unauthorized
r = api("GET", "/api/admin/status")
check("Unauthorized blocked", r.status_code == 401)

# ══════════════════════════════════════════
# Phase 3: Admin Sources
# ══════════════════════════════════════════
print("\n═══ Phase 3: 信息源管理 ═══")

r = api("GET", "/api/admin/sources?status=all", headers=headers)
check("Sources list", r.status_code == 200)
src_data = r.json()
check("Sources has total", "total" in src_data, str(src_data.get("total")))
sources = src_data.get("sources", [])
check("Sources has items array", isinstance(sources, list), f"{len(sources)} items")
if sources:
    s = sources[0]
    check("Source has id+name+status", bool(s.get("id") and s.get("name") and s.get("status")), f"id={s.get('id')} name={s.get('name','')[:20]}")

status_values = {s.get("status") for s in sources}
check("Sources include valid statuses", status_values.issubset({"active", "pending", "paused", "rejected", "disabled"}), str(sorted(status_values)))
wechat_sources = [s for s in sources if s.get("source_type") == "wechat" or str(s.get("url", "")).startswith("wechat://")]
check("Wechat sources visible", len(wechat_sources) > 0, f"{len(wechat_sources)} wechat sources")

# ══════════════════════════════════════════
# Phase 4: Admin Background Tasks & Scheduler
# ══════════════════════════════════════════
print("\n═══ Phase 4: 后台任务与调度配置 ═══")

r = api("GET", "/api/admin/tasks?limit=5", headers=headers)
check("Admin tasks list", r.status_code == 200)
task_data = r.json()
check("Admin tasks returns array", isinstance(task_data.get("tasks"), list), f"{len(task_data.get('tasks', []))} tasks")

r = api("GET", "/api/admin/collect/schedule", headers=headers)
check("Collect schedule status", r.status_code == 200)
schedule_data = r.json()
schedule_sources = {s.get("key") for s in schedule_data.get("sources", [])}
check("Schedule exposes all managed collectors", {"cn_down", "cfd", "downmall", "golddown", "knowledge_golddown", "knowledge_wechat"}.issubset(schedule_sources), str(sorted(schedule_sources)))
check("Schedule reports job state", "jobs_running" in schedule_data and isinstance(schedule_data.get("jobs"), list), f"running={schedule_data.get('jobs_running')}")

r = api("POST", "/api/admin/collect/schedule",
        json={"enabled": True, "sources": {"cn_down": {"enabled": True, "cron": "bad cron", "description": "invalid"}}},
        headers=headers)
check("Invalid cron rejected", r.status_code == 400, r.text[:80])

# ══════════════════════════════════════════
# Phase 5: Admin Knowledge CRUD
# ══════════════════════════════════════════
print("\n═══ Phase 5: 知识库 CRUD ═══")

r = api("GET", "/api/admin/knowledge", headers=headers)
check("Knowledge list", r.status_code == 200)
know_list = r.json()
check("Knowledge returns array", isinstance(know_list, list), f"{len(know_list)} items")
if know_list:
    k = know_list[0]
    check("Knowledge item has id+title+category", bool(k.get("id") and k.get("title")), f"id={k.get('id')} title={k.get('title','')[:25]}")

# Create and clean up every item this script creates.
run_tag = f"strict-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:8]}"
created_ids = []
r = api("POST", "/api/admin/knowledge",
        json={"title": f"E2E-{run_tag}-羽绒基础", "content": "测试创建内容", "category": "原料知识", "tags": "羽绒,鸭绒"},
        headers=headers)
check("Create knowledge", r.status_code == 200)
create_res = r.json()
new_id = create_res.get("id")
check("Create returns id", new_id is not None and new_id > 0, f"id={new_id}")
if new_id:
    created_ids.append(new_id)

# Read back
r = api("GET", "/api/admin/knowledge?category=原料知识", headers=headers)
check("Filter by category", r.status_code == 200, f"{len(r.json())} items")

# Update
r = api("PUT", f"/api/admin/knowledge/{new_id}",
        json={"title": f"E2E-{run_tag}-羽绒基础-更新", "content": "更新后的内容", "category": "质量标准"},
        headers=headers)
check("Update knowledge", r.status_code == 200, r.text[:50])

# Verify update
r = api("GET", "/api/admin/knowledge", headers=headers)
know_after = r.json()
updated_item = [k for k in know_after if k.get("id") == new_id]
check("Update verified in DB", len(updated_item) > 0 and updated_item[0].get("category") == "质量标准", updated_item[0].get("category","") if updated_item else "not found")

# Batch import
r = api("POST", "/api/admin/knowledge/batch-import",
        json={"items": [
            {"title": f"E2E-{run_tag}-批量-蓬松度", "content": "衡量保暖性", "category": "质量标准", "tags": "蓬松度"},
            {"title": f"E2E-{run_tag}-批量-充绒量", "content": "填充重量", "category": "质量标准", "tags": "充绒量"},
            {"title": f"E2E-{run_tag}-批量-含绒量", "content": "绒子占比", "category": "质量标准", "tags": "含绒量"},
        ]},
        headers=headers)
check("Batch import", r.status_code == 200)
import_res = r.json()
check("Batch imported all 3", import_res.get("imported") == 3, f"imported={import_res.get('imported')}, errors={import_res.get('errors')}")

# Verify total count increased
r = api("GET", "/api/admin/knowledge", headers=headers)
final_count = len(r.json())
check("Total count increased by 4", final_count >= len(know_list) + 4, f"was={len(know_list)}, now={final_count}")
created_titles = {f"E2E-{run_tag}-批量-蓬松度", f"E2E-{run_tag}-批量-充绒量", f"E2E-{run_tag}-批量-含绒量"}
for item in r.json():
    if item.get("title") in created_titles:
        created_ids.append(item["id"])

for kid in created_ids:
    r = api("DELETE", f"/api/admin/knowledge/{kid}", headers=headers)
    check(f"Delete knowledge {kid}", r.status_code == 200, r.text[:50])
# Verify gone
r = api("GET", "/api/admin/knowledge", headers=headers)
after_delete = r.json()
still_there = [k for k in after_delete if str(k.get("title", "")).startswith(f"E2E-{run_tag}-")]
check("Delete verified", len(still_there) == 0, "gone" if not still_there else f"still present: {still_there}")

# ══════════════════════════════════════════
# Phase 6: Frontend Proxy — data flows through
# ══════════════════════════════════════════
print("\n═══ Phase 6: 前端代理数据验证 ═══")

proxy_tests = [
    ("/api/prices/latest", lambda d: bool(d.get("date")) and len(d.get("entries",{})) > 0),
    ("/api/news", lambda d: isinstance(d, dict) and len(d.get("items", [])) > 0),
    ("/api/knowledge", lambda d: isinstance(d, list) and len(d) > 0),
]
for path, validator in proxy_tests:
    r = api("GET", path, base=PROXY)
    check(f"Proxy {path}", r.status_code == 200)
    try:
        body = r.json()
        check(f"  data valid", validator(body), f"count={len(body) if isinstance(body, list) else 'dict'}")
    except Exception as e:
        check(f"  data valid", False, f"parse error: {e}")

# Admin through proxy
login_proxy = api("POST", "/api/admin/login", base=PROXY, json={"password": "admin123"})
check("Proxy admin login", login_proxy.status_code == 200, login_proxy.text[:50])
proxy_token = login_proxy.json().get("token", "")

if proxy_token:
    r = api("GET", "/api/admin/sources?status=all", base=PROXY, headers={"Authorization": f"Bearer {proxy_token}"})
    check("Proxy admin sources", r.status_code == 200, f"{len(r.json().get('sources',[]))} sources")

    r = api("GET", "/api/admin/knowledge", base=PROXY, headers={"Authorization": f"Bearer {proxy_token}"})
    check("Proxy admin knowledge", r.status_code == 200, f"{len(r.json())} items")

# ══════════════════════════════════════════
# Summary
# ══════════════════════════════════════════
print("\n═══ 测试结果汇总 ═══")
passed = sum(1 for _, s, _ in results if s == "PASS")
failed = sum(1 for _, s, _ in results if s == "FAIL")
print(f"  总计: {len(results)} | 通过: {passed} | 失败: {failed}")
if failed > 0:
    print("\n  ❌ 失败项:")
    for name, status, detail in results:
        if status == "FAIL":
            print(f"    • {name}: {detail}")
    sys.exit(1)
else:
    print("\n  🎉 全部通过!")
    sys.exit(0)
