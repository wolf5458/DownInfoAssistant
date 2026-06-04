"""
唐贸羽绒城采集器 (downmall.com)
数据类型：
  - 服装标（type=1白鹅/2灰鹅/3灰鸭/4白鸭）× 规格（70%/80%/90%）
  - 清水货（type=1~4，欧标100%）
  - 原料绒（按产区：台前/贵港/湖南/四川/广东/江苏/广西等）
  - 原料毛（按产区）

接口类型：AJAX GET，返回 JSON
  URL: http://www.downmall.com/index.do?ac=init_price_trend_data&type={bird_type}
  type: 1=白鹅, 2=灰鹅, 3=灰鸭, 4=白鸭
  
响应字段：
  bjsjList: 日期列表（历史全量）
  ggrpriceList1: 70%规格绒价格序列
  ggrpriceList2: 80%规格绒价格序列  
  ggrpriceList3: 90%规格绒价格序列
  bzMap: 参考标准说明（含含绒量信息）
"""

import json, sys, time, urllib.request, urllib.parse

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

SOURCE_NAME  = "downmall"
SOURCE_LABEL = "唐贸羽绒城"
SOURCE_URL   = "http://www.downmall.com/index.do"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "http://www.downmall.com/index.do",
    "X-Requested-With": "XMLHttpRequest",
    "Accept": "application/json, text/javascript, */*; q=0.01",
}

# 禽类 ID → 名称映射
BIRD_TYPE_MAP = {
    "1": "白鹅绒",
    "2": "灰鹅绒",
    "3": "灰鸭绒",
    "4": "白鸭绒",
}

# 品类 → 规格列表（对应 ggrpriceList1/2/3）
SPEC_LIST = ["70", "80", "90"]

# 原料绒产区列表（从 bzMap key 推断）
RAW_DOWN_REGIONS = {
    "tq": "台前",
    "gg": "贵港",
    "hn": "湖南",
    "sc": "四川",
    "gd": "广东",
    "js": "江苏",
    "gx": "广西",
}

# 原料绒字段映射（type=4 白鸭, index=2）
# 根据唐贸羽绒城 API 实际数据，原料绒产区为：台前、贵港
RAW_DOWN_FIELD_MAP = {
    "tqylrpriceList": "台前",
    "ggylrpriceList": "贵港",
}

# 原料毛字段映射（type=4 白鸭, index=3）
# 根据唐贸羽绒城 API 实际数据，原料毛产区为：山东、广东、徐州
RAW_FEATHER_FIELD_MAP = {
    "ylrpriceList": "山东",      # 无前缀 = 山东
    "gzylrpriceList": "广东",    # gz = 广东
    "xzylmpriceList": "徐州",    # xz = 徐州
}

# 原料数据使用的 bird_type（必须用白鸭 type=4）
RAW_MATERIAL_BIRD_TYPE = "4"


def _post_price_data(bird_type, index, retries=3):
    """
    POST 请求价格数据（接口必须用 POST，GET 返回空）
    bird_type: 1=白鹅 2=灰鹅 3=灰鸭 4=白鸭
    index: 0=服装标 1=清水货 2=原料绒 3=原料毛
    """
    url = "http://www.downmall.com/index.do?ac=init_price_trend_data"
    post_data = urllib.parse.urlencode({"type": bird_type, "_index": index}).encode("utf-8")
    post_headers = {**HEADERS, "Content-Type": "application/x-www-form-urlencoded"}
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=post_data, headers=post_headers, method="POST")
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if data.get("code") == 1000:
                    return data
                code = data.get("code")
                print(f"  [downmall] type={bird_type} index={index} 异常 code={code}")
                return None
        except Exception as e:
            print(f"  [downmall] type={bird_type} index={index} 第{attempt+1}次失败: {e}")
            if attempt < retries - 1:
                time.sleep(2)
    return None


def _fetch_bird_data(bird_type, retries=3):
    """获取单个禽类的服装标历史数据（index=0）"""
    return _post_price_data(bird_type, index=0, retries=retries)


def _safe_float(v):
    """安全转 float，空字符串/None 返回 None"""
    if v is None or v == '' or v == 'null':
        return None
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def fetch_all_history():
    """
    获取唐贸羽绒城全量历史价格数据（服装标 × 4品类 × 3规格）
    
    返回：
    {
      "source": "downmall",
      "status": "success",
      "date_series": ["2017-06-20", "2017-06-26", ...],  # 全局日期序列
      "history": {
        "服装标-白鸭绒-70%": [{"date": "2026-03-20", "unitPrice": 300.0}, ...],
        "服装标-白鸭绒-80%": [...],
        "服装标-白鸭绒-90%": [...],
        ...
      },
      "raw_down": {   # 原料绒产区数据
        "台前": [{"date": "...", "unitPrice": ...}, ...],
        ...
      },
      "bz_map": {...}  # 参考标准说明
    }
    """
    print("  → 获取唐贸羽绒城历史数据...")

    result = {
        "source": SOURCE_NAME,
        "status": "success",
        "date_series": [],
        "history": {},
        "raw_down": {},
        "bz_map": {},
    }

    all_success = False

    for bird_type_id, bird_name in BIRD_TYPE_MAP.items():
        data = _fetch_bird_data(bird_type_id)
        if not data:
            print(f"  ✗ [downmall] {bird_name} 获取失败")
            continue

        dates = data.get("bjsjList", [])
        if not dates:
            print(f"  ✗ [downmall] {bird_name} 日期序列为空")
            continue

        # 设置全局日期序列（取最长的那个）
        if len(dates) > len(result["date_series"]):
            result["date_series"] = dates

        # 解析三档规格价格
        for i, spec in enumerate(SPEC_LIST):
            price_key = f"ggrpriceList{i+1}"
            prices = data.get(price_key, [])
            uk = f"服装标-{bird_name}-{spec}%"
            series = []
            for j, date in enumerate(dates):
                if j < len(prices):
                    p = _safe_float(prices[j])
                    if p and p > 0:
                        series.append({"date": date, "unitPrice": p})
            if series:
                result["history"][uk] = series
                all_success = True

        # 保存 bzMap（标准说明）
        bz = data.get("bzMap", {})
        if bz:
            result["bz_map"].update(bz)

        print(f"    ✓ [downmall] {bird_name}: 70%/80%/90% × {len(dates)} 期")
        time.sleep(0.5)

    # 采集原料绒历史数据（使用 type=4 白鸭, index=2）
    print("  → 获取原料绒历史数据...")
    raw_down_data = _post_price_data(RAW_MATERIAL_BIRD_TYPE, index=2)
    if raw_down_data:
        rd_dates = raw_down_data.get("bjsjList", [])
        if len(rd_dates) > len(result["date_series"]):
            result["date_series"] = rd_dates
        raw_count = 0
        for field, region in RAW_DOWN_FIELD_MAP.items():
            prices = raw_down_data.get(field, [])
            series = []
            for j, d in enumerate(rd_dates):
                if j < len(prices):
                    p = _safe_float(prices[j])
                    # 原料绒价格应在 200-600 元/kg 范围内
                    if p and 200 <= p <= 600:
                        series.append({"date": d, "unitPrice": p})
            # 只保留有足够数据点的产区（至少10期）
            if len(series) >= 10:
                result["raw_down"][f"原料绒-{region}"] = series
                raw_count += 1
        # 保存 bzMap
        bz = raw_down_data.get("bzMap", {})
        if bz:
            result["bz_map"].update(bz)
        print(f"    ✓ [downmall] 原料绒: {raw_count} 个产区有数据")
        all_success = True
    else:
        print("    ✗ [downmall] 原料绒获取失败")
    time.sleep(0.5)

    # 采集原料毛历史数据（使用 type=4 白鸭, index=3）
    print("  → 获取原料毛历史数据...")
    raw_feather_data = _post_price_data(RAW_MATERIAL_BIRD_TYPE, index=3)
    if raw_feather_data:
        rf_dates = raw_feather_data.get("bjsjList", [])
        if len(rf_dates) > len(result["date_series"]):
            result["date_series"] = rf_dates
        rf_count = 0
        for field, region in RAW_FEATHER_FIELD_MAP.items():
            prices = raw_feather_data.get(field, [])
            series = []
            for j, d in enumerate(rf_dates):
                if j < len(prices):
                    p = _safe_float(prices[j])
                    # 原料毛价格应在 20-100 元/kg 范围内
                    if p and 20 <= p <= 100:
                        series.append({"date": d, "unitPrice": p})
            # 只保留有足够数据点的产区（至少10期）
            if len(series) >= 10:
                # 存储到 raw_feather 字段
                if "raw_feather" not in result:
                    result["raw_feather"] = {}
                result["raw_feather"][f"原料毛-{region}"] = series
                rf_count += 1
        bz = raw_feather_data.get("bzMap", {})
        if bz:
            result["bz_map"].update(bz)
        print(f"    ✓ [downmall] 原料毛: {rf_count} 个产区有数据")
        all_success = True
    else:
        print("    ✗ [downmall] 原料毛获取失败")

    if not all_success:
        result["status"] = "error"
        print("  ✗ [downmall] 所有品类获取失败")
    else:
        total_series = len(result["history"])
        total_raw = len(result["raw_down"])
        print(f"  ✓ [downmall] 共 {total_series} 个服装标序列, {total_raw} 个原料序列, {len(result['date_series'])} 期历史数据")

    return result


def fetch_latest_snapshot(history_data=None):
    """
    从历史数据中提取最新一期的价格快照，格式对齐 unified 结构
    
    返回：
    {
      "date": "2026-03-20",
      "unified": {
        "服装标-白鸭绒-70%": {"unitPrice": 300.0, "source": "downmall", ...},
        ...
      }
    }
    """
    if history_data is None:
        history_data = fetch_all_history()

    if history_data.get("status") != "success":
        return {"date": "", "unified": {}}

    dates = history_data.get("date_series", [])
    if not dates:
        return {"date": "", "unified": {}}

    latest_date = max(dates)
    unified = {}

    # 处理服装标历史数据
    for uk, series in history_data.get("history", {}).items():
        # 找最近一期
        latest_point = None
        for pt in reversed(series):
            if pt["date"] <= latest_date:
                latest_point = pt
                break

        if latest_point:
            parts = uk.split("-")  # "服装标-白鸭绒-70%"
            std_name = parts[0] if len(parts) > 0 else ""
            feather_type = parts[1] if len(parts) > 1 else ""
            spec_str = parts[2].replace("%", "") if len(parts) > 2 else "0"

            # 计算七日涨跌（找7天前的价格）
            seven_days_ago = _find_price_before(series, latest_point["date"], days=7)
            change = None
            if seven_days_ago and seven_days_ago > 0:
                change = round((latest_point["unitPrice"] - seven_days_ago) / seven_days_ago * 100, 2)

            unified[uk] = {
                "unitPrice":           latest_point["unitPrice"],
                "sevenDayFluctuation": change,
                "source":              SOURCE_NAME,
                "standard":            std_name,
                "featherType":         feather_type,
                "specification":       int(spec_str) if spec_str.isdigit() else 0,
                "dataDate":            latest_point["date"],
            }

    # 处理原料绒数据
    for uk, series in history_data.get("raw_down", {}).items():
        # uk 格式: "原料绒-台前"
        parts = uk.split("-")
        std_name = parts[0] if len(parts) > 0 else ""
        region = parts[1] if len(parts) > 1 else ""

        if not series:
            continue

        # 找最新一期有价格的记录
        latest_point = None
        for pt in reversed(series):
            if pt["date"] <= latest_date:
                latest_point = pt
                break

        if not latest_point:
            continue

        # 计算七日涨跌
        seven_days_ago = _find_price_before(series, latest_point["date"], days=7)
        change = None
        if seven_days_ago and seven_days_ago > 0:
            change = round((latest_point["unitPrice"] - seven_days_ago) / seven_days_ago * 100, 2)

        unified[uk] = {
            "unitPrice":           latest_point["unitPrice"],
            "sevenDayFluctuation": change,
            "source":              SOURCE_NAME,
            "standard":            std_name,
            "featherType":         region,
            "specification":       0,
            "dataDate":            latest_point["date"],
            "isRawMaterial":       True,
        }

    # 处理原料毛数据
    for uk, series in history_data.get("raw_feather", {}).items():
        # uk 格式: "原料毛-广州"
        parts = uk.split("-")
        std_name = parts[0] if len(parts) > 0 else ""
        region = parts[1] if len(parts) > 1 else ""

        if not series:
            continue

        # 找最新一期有价格的记录
        latest_point = None
        for pt in reversed(series):
            if pt["date"] <= latest_date:
                latest_point = pt
                break

        if not latest_point:
            continue

        # 计算七日涨跌
        seven_days_ago = _find_price_before(series, latest_point["date"], days=7)
        change = None
        if seven_days_ago and seven_days_ago > 0:
            change = round((latest_point["unitPrice"] - seven_days_ago) / seven_days_ago * 100, 2)

        unified[uk] = {
            "unitPrice":           latest_point["unitPrice"],
            "sevenDayFluctuation": change,
            "source":              SOURCE_NAME,
            "standard":            std_name,
            "featherType":         region,
            "specification":       0,
            "dataDate":            latest_point["date"],
            "isRawMaterial":       True,
        }

    return {
        "date": latest_date,
        "unified": unified,
    }


def _find_price_before(series, ref_date, days=7):
    """找 ref_date 之前约 days 天的价格"""
    from datetime import datetime, timedelta
    try:
        ref = datetime.strptime(ref_date, "%Y-%m-%d")
        target = ref - timedelta(days=days)
    except ValueError:
        return None

    closest = None
    min_diff = float('inf')
    for pt in series:
        try:
            pt_date = datetime.strptime(pt["date"], "%Y-%m-%d")
            diff = abs((ref - pt_date).days - days)
            if pt_date <= ref and diff < min_diff:
                min_diff = diff
                closest = pt["unitPrice"]
        except ValueError:
            continue
    return closest


def _extract_raw_down_data(result):
    """从 bz_map 中提取原料绒/原料毛数据
    
    解析 bz_map 中的 key:
    - ylrbz: 原料绒标准 (ylr = 原料绒)
    - ylmbz: 原料毛标准 (ylm = 原料毛)
    
    格式: {prefix}{region_code}
    例如: jsylrbz = 江苏原料绒, tqylrbz = 台前原料绒
    """
    bz_map = result.get("bz_map", {})
    if not bz_map:
        return
    
    # 区域代码映射（从 bz_map key 推断）
    region_map = {
        "js": "江苏", "xz": "徐州", "gg": "贵港", "gzhy": "贵州", "hn": "湖南",
        "tq": "台前", "gd": "广东", "sd": "山东", "sc": "四川", "gx": "广西"
    }
    
    dates = result.get("date_series", [])
    if not dates:
        return
    
    # 遍历 bz_map 查找原料数据
    for raw_key, raw_desc in bz_map.items():
        if not raw_desc or len(raw_desc.strip()) < 5:
            continue
            
        # 判断是原料绒还是原料毛
        is_raw_down = "原料绒" in raw_desc
        is_raw_feather = "原料毛" in raw_desc or "羽绒毛" in raw_desc
        
        if not (is_raw_down or is_raw_feather):
            continue
        
        # 提取区域名
        region_name = None
        for code, name in region_map.items():
            if raw_key.startswith(code):
                region_name = name
                break
        
        if not region_name:
            # 从描述中提取区域
            for name in region_map.values():
                if name in raw_desc:
                    region_name = name
                    break
        
        if not region_name:
            region_name = raw_key  # fallback
        
        # 确定标准类型
        std_type = "原料绒" if is_raw_down else "原料毛"
        
        # 从描述中提取参考含绒量（如果有）
        import re
        spec_match = re.search(r'(\d{1,3})%', raw_desc)
        spec = int(spec_match.group(1)) if spec_match else 0
        
        # 生成 unified key
        uk = f"{std_type}-{region_name}"
        if spec > 0:
            uk += f"-{spec}%"
        
        # 创建价格序列（所有日期都设为0，实际价格需要从其他接口获取）
        # 注：当前接口不提供原料历史价格，这里只创建空序列
        result["raw_down"][uk] = []
        
    print(f"    ⚙ [downmall] 识别到 {len(result['raw_down'])} 个原料数据")


def test():
    """测试函数"""
    print("\n=== 唐贸羽绒城 测试 ===\n")
    history = fetch_all_history()
    print(f"\n状态: {history['status']}")
    print(f"日期范围: {history['date_series'][0] if history['date_series'] else '无'} ~ {history['date_series'][-1] if history['date_series'] else '无'}")
    print(f"历史序列数: {len(history['history'])}")
    print("\n最新快照:")
    snap = fetch_latest_snapshot(history)
    print(f"最新日期: {snap['date']}")
    for k, v in list(snap['unified'].items())[:4]:
        print(f"  {k}: {v['unitPrice']} 元/kg")
    print("\n参考标准说明:")
    for k, v in list(history['bz_map'].items())[:3]:
        if v:
            print(f"  {k}: {v}")


if __name__ == "__main__":
    test()
