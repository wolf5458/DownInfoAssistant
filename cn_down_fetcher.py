"""
羽绒金网采集器 (cn-down.com)
数据类型：服装标/寝具标/国标/欧标/美标/日标 × 品类 × 规格
接口类型：POST JSON API，无需登录
"""

import json, os, time, sys, urllib.request, urllib.parse
from datetime import datetime, timedelta

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

BASE_URL = "https://www.cn-down.com/cndown/api/portal"
HEADERS = {
    "Content-Type": "application/json; charset=UTF-8",
    "accessToken": "",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://www.cn-down.com/market",
    "Origin": "https://www.cn-down.com",
}

SOURCE_NAME = "cn_down"
SOURCE_LABEL = "羽绒金网"
SOURCE_URL = "https://www.cn-down.com/market"


# ─────────────────────────── HTTP ───────────────────────────
def _request(method, path, payload=None, params=None, retries=3):
    url = f"{BASE_URL}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=data, headers=HEADERS, method=method)
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"  [cn_down {method}] {path} 第{attempt+1}次失败: {e}")
            if attempt < retries - 1:
                time.sleep(2)
    return {"code": -1, "data": None}

def post(path, payload=None): return _request("POST", path, payload or {})
def get(path, params=None):   return _request("GET",  path, params=params)


# ─────────────────────────── API ────────────────────────────
def last_data_date():
    r = post("/featherPrice/lastDataDate")
    return r.get("data", "") if r.get("code") == 200 else ""

def get_standards():
    r = get("/featherStandard/getFeatherStandardList")
    return r.get("data", []) if r.get("code") == 200 else []

def get_price_info():
    r = get("/featherPrice/getFeatherPriceInfo")
    return r.get("data", {}) if r.get("code") == 200 else {}

def get_price_list(standard_id, publish_date):
    r = post("/featherPrice/getFeatherPriceDataList",
             {"standardId": str(standard_id), "publishDate": publish_date})
    if r.get("code") == 200 and r.get("data"):
        return r["data"]
    return {}

def get_grading_standard(publish_date):
    r = post("/featherPrice/gradingStandard", {"publishDate": publish_date})
    return r.get("data", {}) if r.get("code") == 200 else {}

def get_key_analysis(standard_id, start_date, end_date):
    r = post("/featherPrice/getFeatherPriceKeyDataAnalysis", {
        "standardId": str(standard_id),
        "startDate": start_date,
        "endDate": end_date,
    })
    return r.get("data", {}) if r.get("code") == 200 else {}


# ─────────────────────────── 采集单日 ───────────────────────────
def fetch_one_day(standards, date):
    """
    采集某天的完整行情数据
    返回:
    {
      "date": "2026-03-20",
      "source": "cn_down",
      "price_data": {
        "1": {"白鹅绒": [records], ...},
        ...
      },
      "grading": {...},
      "key_analysis": {"1": {...}, ...},
      "unified": {
        "服装标-白鹅绒-95": {"unitPrice": 597.98, "sevenDayFluctuation": -2.3, ...},
        ...
      }
    }
    """
    result = {
        "date": date,
        "source": SOURCE_NAME,
        "price_data": {},
        "grading": {},
        "key_analysis": {},
        "unified": {}
    }

    # 标准 ID -> 标准短名 映射（用于 unified_key）
    std_short = _build_std_short_map(standards)

    for std in standards:
        std_id = str(std["id"])
        std_name = std.get("standardName", std_id)
        records = get_price_list(std_id, date)
        if records:
            result["price_data"][std_id] = records
            total = sum(len(v) for v in records.values())
            print(f"    ✓ [cn_down] {std_name}: {total} 条")

            # 构建 unified
            short = std_short.get(std_id, std_name)
            for feather_type, recs in records.items():
                for rec in recs:
                    spec = int(float(rec.get("specification", 0)))
                    uk = f"{short}-{feather_type}-{spec}%"
                    result["unified"][uk] = {
                        "unitPrice":            rec.get("unitPrice"),
                        "price":                rec.get("price"),
                        "sevenDayFluctuation":  rec.get("sevenDayFluctuation"),
                        "comparedLastYear":     rec.get("comparedLastYear"),
                        "source":               SOURCE_NAME,
                        "standard":             short,
                        "featherType":          feather_type,
                        "specification":        spec,
                    }
        else:
            print(f"    - [cn_down] {std_name}: 无数据")
        time.sleep(0.25)

    grading = get_grading_standard(date)
    if grading:
        result["grading"] = grading
        print(f"    ✓ [cn_down] 质量分级: {sum(len(v) for v in grading.values())} 条")

    for std in standards:
        std_id = str(std["id"])
        if std_id not in result["price_data"]:
            continue
        analysis = get_key_analysis(std_id, date, date)
        if analysis:
            result["key_analysis"][std_id] = analysis
        time.sleep(0.2)

    return result


def _build_std_short_map(standards):
    """将标准 ID 映射为短名（服装标/寝具标/等）"""
    short_map = {}
    for s in standards:
        sid = str(s["id"])
        name = s.get("standardName", "")
        # 从全名提取短名
        if "服装" in name or "14272" in name:
            short_map[sid] = "服装标"
        elif "寝具" in name or "22853" in name or "1193" in name:
            short_map[sid] = "寝具标"
        elif "国标" in name or "GB" in name.upper():
            short_map[sid] = "国标"
        elif "欧标" in name or "EN" in name:
            short_map[sid] = "欧标"
        elif "美标" in name or "IDFL" in name or "RDS" in name:
            short_map[sid] = "美标"
        elif "日标" in name or "JIS" in name:
            short_map[sid] = "日标"
        else:
            short_map[sid] = name[:4] if len(name) >= 4 else name
    return short_map


# ─────────────────────────── 兼容接口 ───────────────────────────
def fetch_and_parse():
    """获取并解析羽绒金网数据（兼容接口）"""
    from datetime import datetime
    standards = get_standards()
    result = fetch_one_day(standards, datetime.now().strftime("%Y-%m-%d"))
    return result.get("unified", {})
