#!/usr/bin/env python3
"""DownInfoAssistant 严格端到端测试 — 验证实际数据，不只是状态码"""

import requests
import json
import time
import sys

BASE = "http://localhost:8000"  # Backend direct
PROXY = "http://localhost:5183"  # Frontend proxy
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

# Find a pending source for approve/reject test
pending = [s for s in sources if s.get("status") == "pending"]
check("Has pending sources", len(pending) > 0, f"{len(pending)}")

if pending:
    pid = pending[0]["id"]
    r = api("POST", f"/api/admin/sources/{pid}/approve", headers=headers)
    check(f"Approve source {pid}", r.status_code == 200, r.text[:80])

    # Verify it changed
    r = api("GET", "/api/admin/sources?status=all", headers=headers)
    updated = r.json().get("sources", [])
    approved = [s for s in updated if s["id"] == pid and s["status"] == "active"]
    check("Approve actually changed status", len(approved) > 0, f"status={approved[0]['status'] if approved else 'not found'}")

    # Reject it back
    r = api("POST", f"/api/admin/sources/{pid}/reject", headers=headers)
    check(f"Reject source {pid}", r.status_code == 200, r.text[:80])

    r = api("GET", "/api/admin/sources?status=all", headers=headers)
    updated = r.json().get("sources", [])
    rejected = [s for s in updated if s["id"] == pid and s["status"] == "rejected"]
    check("Reject actually changed status", len(rejected) > 0)

# Batch operations — use first 3 non-active sources
batch_targets = [s["id"] for s in sources if s.get("status") not in ("active",)][:3]
if batch_targets:
    r = api("POST", "/api/admin/sources/batch",
            json={"action": "reject", "ids": batch_targets},
            headers=headers)
    check("Batch reject", r.status_code == 200, r.text[:100])
    batch_res = r.json()
    check("Batch returned success count", batch_res.get("success", 0) > 0, str(batch_res))
    # Verify in DB
    r = api("GET", "/api/admin/sources?status=all", headers=headers)
    after = r.json().get("sources", [])
    all_rejected = all(
        s["status"] == "rejected"
        for s in after
        if s["id"] in batch_targets
    )
    check("Batch reject verified in DB", all_rejected, "all rejected" if all_rejected else "some not rejected")

# ══════════════════════════════════════════
# Phase 4: Admin Knowledge CRUD
# ══════════════════════════════════════════
print("\n═══ Phase 4: 知识库 CRUD ═══")

r = api("GET", "/api/admin/knowledge", headers=headers)
check("Knowledge list", r.status_code == 200)
know_list = r.json()
check("Knowledge returns array", isinstance(know_list, list), f"{len(know_list)} items")
if know_list:
    k = know_list[0]
    check("Knowledge item has id+title+category", bool(k.get("id") and k.get("title")), f"id={k.get('id')} title={k.get('title','')[:25]}")

# Create
r = api("POST", "/api/admin/knowledge",
        json={"title": "E2E-羽绒基础", "content": "测试创建内容", "category": "原料知识", "tags": "羽绒,鸭绒"},
        headers=headers)
check("Create knowledge", r.status_code == 200)
create_res = r.json()
new_id = create_res.get("id")
check("Create returns id", new_id is not None and new_id > 0, f"id={new_id}")

# Read back
r = api("GET", "/api/admin/knowledge?category=原料知识", headers=headers)
check("Filter by category", r.status_code == 200, f"{len(r.json())} items")

# Update
r = api("PUT", f"/api/admin/knowledge/{new_id}",
        json={"title": "E2E-羽绒基础-更新", "content": "更新后的内容", "category": "质量标准"},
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
            {"title": "批量-蓬松度", "content": "衡量保暖性", "category": "质量标准", "tags": "蓬松度"},
            {"title": "批量-充绒量", "content": "填充重量", "category": "质量标准", "tags": "充绒量"},
            {"title": "批量-含绒量", "content": "绒子占比", "category": "质量标准", "tags": "含绒量"},
        ]},
        headers=headers)
check("Batch import", r.status_code == 200)
import_res = r.json()
check("Batch imported all 3", import_res.get("imported") == 3, f"imported={import_res.get('imported')}, errors={import_res.get('errors')}")

# Verify total count increased
r = api("GET", "/api/admin/knowledge", headers=headers)
final_count = len(r.json())
check("Total count increased by 4", final_count >= len(know_list) + 4, f"was={len(know_list)}, now={final_count}")

# Delete
r = api("DELETE", f"/api/admin/knowledge/{new_id}", headers=headers)
check("Delete knowledge", r.status_code == 200, r.text[:50])
# Verify gone
r = api("GET", "/api/admin/knowledge", headers=headers)
after_delete = r.json()
still_there = [k for k in after_delete if k.get("id") == new_id]
check("Delete verified", len(still_there) == 0, "gone" if not still_there else f"still present: {still_there}")

# ══════════════════════════════════════════
# Phase 5: Frontend Proxy — data flows through
# ══════════════════════════════════════════
print("\n═══ Phase 5: 前端代理数据验证 ═══")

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
