"""
统一数据采集器 - 多源数据整合
Unified Data Fetcher - Multi-source Data Integration

输出统一格式的羽绒价格数据，遵循 DATA_MODEL.md 规范
"""

import json
import os
import sys
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

# 添加项目根目录和后端目录到路径
_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_BACKEND_DIR)
sys.path.insert(0, _BACKEND_DIR)
sys.path.insert(0, _PROJECT_ROOT)

from data_model import (
    UnifiedPriceEntry, DailyPriceSnapshot, QualityMetrics,
    CNDownConverter, CFDConverter, DownmallConverter,
    DataValidator, DataMerger, generate_sku,
    FEATHER_TYPE_ALIASES, STANDARD_ALIASES
)
from database import insert_prices_batch, get_prices_by_date, get_latest_date

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


# ═══════════════════════════════════════════════════════════════
# 羽绒金网采集
# ═══════════════════════════════════════════════════════════════

def fetch_cn_down(date: str) -> DailyPriceSnapshot:
    """采集羽绒金网数据，返回统一格式"""
    try:
        import cn_down_fetcher as cnd

        # 获取标准列表
        standards = cnd.get_standards()
        if not standards:
            print("  [cn_down] 无标准数据")
            return DailyPriceSnapshot(date=date, sources=["cn_down"])

        # 构建标准映射
        std_map = {}
        for s in standards:
            sid = str(s["id"])
            name = s.get("standardName", "")
            if "服装" in name or "14272" in name:
                std_map[sid] = "FB"
            elif "寝具" in name or "22853" in name:
                std_map[sid] = "QB"
            elif "国标" in name or name.upper().startswith("GB"):
                std_map[sid] = "GB"
            elif "欧标" in name or "EN" in name:
                std_map[sid] = "EN"
            elif "美标" in name or "IDFL" in name:
                std_map[sid] = "US"
            elif "日标" in name or "JIS" in name:
                std_map[sid] = "JP"
            elif "水洗" in name or "净绒" in name:
                # 水洗羽绒/净绒 是独立品类，不计入成品绒标准
                # 跳过：不添加到 std_map
                pass
            else:
                # 其他未知标准，记录日志但不映射
                print(f"  [cn_down] 跳过未知标准: ID={sid}, 名称={name}")
                pass

        # 获取价格数据
        raw_data = cnd.fetch_one_day(standards, date)
        snapshot = DailyPriceSnapshot(date=date, sources=["cn_down"])

        # 转换为统一格式
        for std_id, categories in raw_data.get("price_data", {}).items():
            # 只处理已映射的标准，跳过水洗羽绒等特殊品类
            if std_id not in std_map:
                continue
            standard = std_map[std_id]
            for category_name, items in categories.items():
                if not isinstance(items, list):
                    continue
                for item in items:
                    try:
                        entry = CNDownConverter.convert(item, standard, date)
                        snapshot.entries[entry.sku] = entry
                    except Exception as e:
                        print(f"  [cn_down] 转换失败: {e}")

        print(f"  ✓ [cn_down] {len(snapshot.entries)} 条")
        return snapshot

    except Exception as e:
        print(f"  ✗ [cn_down] 采集失败: {e}")
        return DailyPriceSnapshot(date=date, sources=["cn_down"])


# ═══════════════════════════════════════════════════════════════
# 中国羽绒信息网采集
# ═══════════════════════════════════════════════════════════════

def fetch_cfd(date: str) -> DailyPriceSnapshot:
    """采集中国羽绒信息网数据"""
    try:
        import cfd_fetcher as cfd

        raw_data = cfd.fetch_latest()
        snapshot = DailyPriceSnapshot(date=date, sources=["cfd"])

        # cfd 数据已包含 unified 格式，需要转换 SKU
        for key, item in raw_data.get("unified", {}).items():
            # 解析原有格式: "服装标-白鸭绒-90%"
            parts = key.split("-")
            if len(parts) >= 3:
                std_name = parts[0]
                feather_name = parts[1]
                spec_str = parts[2].replace("%", "")

                standard = STANDARD_ALIASES.get(std_name, "FB")
                feather_type = FEATHER_TYPE_ALIASES.get(feather_name, "WD")
                spec = int(spec_str) if spec_str.isdigit() else 90

                sku = generate_sku(standard, feather_type, spec)

                entry = UnifiedPriceEntry(
                    sku=sku,
                    standard=standard,
                    feather_type=feather_type,
                    specification=spec,
                    price=item.get("price", 0),
                    unit_price=item.get("unitPrice", 0),
                    seven_day_fluctuation=item.get("sevenDayFluctuation", 0),
                    compared_last_year=item.get("comparedLastYear", 0),
                    date=date,
                    source="cfd",
                )
                snapshot.entries[sku] = entry

        print(f"  ✓ [cfd] {len(snapshot.entries)} 条")
        return snapshot

    except Exception as e:
        print(f"  ✗ [cfd] 采集失败: {e}")
        return DailyPriceSnapshot(date=date, sources=["cfd"])


# ═══════════════════════════════════════════════════════════════
# 唐贸羽绒城采集
# ═══════════════════════════════════════════════════════════════

def fetch_downmall(date: str) -> DailyPriceSnapshot:
    """采集唐贸羽绒城数据"""
    try:
        import downmall_fetcher as dm

        history = dm.fetch_all_history()
        snapshot_data = dm.fetch_latest_snapshot(history)
        snapshot = DailyPriceSnapshot(date=date, sources=["downmall"])

        # 转換 unified 格式
        for key, item in snapshot_data.get("unified", {}).items():
            parts = key.split("-")

            # 处理原料绒/原料毛数据: "原料绒-台前" 或 "原料毛-广州"
            if len(parts) == 2 and parts[0] in ["原料绒", "原料毛"]:
                std_name = parts[0]
                region = parts[1]

                # 原料绒使用特殊标准代码
                standard = "RD" if std_name == "原料绒" else "RF"  # Raw Down / Raw Feather
                sku = f"{standard}-{region}-0"  # 规格为0

                entry = UnifiedPriceEntry(
                    sku=sku,
                    standard=standard,
                    feather_type=region,  # 产区作为featherType
                    specification=0,
                    price=item.get("price", 0),
                    unit_price=item.get("unitPrice", 0),
                    seven_day_fluctuation=item.get("sevenDayFluctuation", 0),
                    compared_last_year=item.get("comparedLastYear", 0),
                    date=item.get("dataDate", date),
                    source="downmall",
                )
                snapshot.entries[sku] = entry
                continue

            # 标准格式: "服装标-白鸭绒-90%"
            if len(parts) >= 3:
                std_name = parts[0]
                feather_name = parts[1]
                spec_str = parts[2].replace("%", "")

                standard = STANDARD_ALIASES.get(std_name, "FB")
                feather_type = FEATHER_TYPE_ALIASES.get(feather_name, "WD")
                spec = int(spec_str) if spec_str.isdigit() else 90

                sku = generate_sku(standard, feather_type, spec)

                entry = UnifiedPriceEntry(
                    sku=sku,
                    standard=standard,
                    feather_type=feather_type,
                    specification=spec,
                    price=item.get("price", 0),
                    unit_price=item.get("unitPrice", 0),
                    date=date,
                    source="downmall",
                )
                snapshot.entries[sku] = entry

        print(f"  ✓ [downmall] {len(snapshot.entries)} 条")
        return snapshot

    except Exception as e:
        print(f"  ✗ [downmall] 采集失败: {e}")
        return DailyPriceSnapshot(date=date, sources=["downmall"])


# ═══════════════════════════════════════════════════════════════
# 涨跌幅计算
# ═══════════════════════════════════════════════════════════════

def calculate_fluctuation(history_data: dict, sku: str, current_price: float) -> float:
    """从历史数据计算7日涨跌幅"""
    # 解析 SKU: FB-WD-90 -> 服装标-白鸭绒-90%
    parts = sku.split("-")
    if len(parts) != 3:
        return 0.0

    standard = parts[0]  # FB
    feather_type = parts[1]  # WD, WG, GD, GG
    spec = parts[2]  # 90, 80, 70

    # 构建 history key (服装标-白鸭绒-90%)
    feather_names = {"WD": "白鸭绒", "WG": "白鹅绒", "GD": "灰鸭绒", "GG": "灰鹅绒"}
    feather_name = feather_names.get(feather_type, "白鸭绒")
    history_key = f"服装标-{feather_name}-{spec}%"

    history = history_data.get("history", {})
    if history_key not in history:
        return 0.0

    series = history[history_key]
    if len(series) < 2:
        return 0.0

    # 数据是倒序的：series[0] 是最旧的，series[-1] 是最新的
    # 找到当前价格对应的位置
    current_idx = len(series) - 1  # 默认使用最新数据
    min_diff = abs(series[-1].get("unitPrice", 0) - current_price)

    for i in range(len(series) - 1, max(len(series) - 30, 0), -1):  # 从最新往前找
        price = series[i].get("unitPrice", 0)
        diff = abs(price - current_price)
        if diff < min_diff:
            min_diff = diff
            current_idx = i

    # 计算7日涨跌幅（往前找7个数据点）
    if current_idx >= 7:
        current = series[current_idx].get("unitPrice", 0)
        prev = series[current_idx - 7].get("unitPrice", 0)
        if prev > 0:
            return round(((current - prev) / prev) * 100, 1)

    return 0.0


def enrich_with_fluctuation(snapshot: DailyPriceSnapshot) -> None:
    """为数据添加涨跌幅信息"""
    try:
        import downmall_fetcher as dm

        print("  → 计算涨跌幅...")
        history_data = dm.fetch_all_history()

        updated_count = 0
        for sku, entry in snapshot.entries.items():
            # 只为服装标数据计算涨跌幅
            if not sku.startswith("FB"):
                continue

            # 计算涨跌幅
            fluctuation = calculate_fluctuation(history_data, sku, entry.our_price or entry.unit_price)

            if fluctuation != 0:
                entry.seven_day_fluctuation = fluctuation
                # 更新 sourcePrices 中的涨跌幅
                for src, sp in entry.source_prices.items():
                    sp.seven_day_fluctuation = fluctuation
                updated_count += 1

        print(f"  ✓ 更新 {updated_count} 条涨跌幅数据")

    except Exception as e:
        print(f"  ✗ 涨跌幅计算失败: {e}")


# ═══════════════════════════════════════════════════════════════
# 统一采集入口
# ═══════════════════════════════════════════════════════════════

def fetch_all_sources(date: str, sources: List[str] = None) -> DailyPriceSnapshot:
    """
    从多个来源采集数据并合并

    Args:
        date: 日期 (YYYY-MM-DD)
        sources: 来源列表，默认全部 ["cn_down", "cfd", "downmall"]

    Returns:
        合并后的 DailyPriceSnapshot
    """
    if sources is None:
        sources = ["cn_down", "cfd", "downmall"]

    print(f"\n{'='*50}")
    print(f"  统一数据采集 - {date}")
    print(f"{'='*50}\n")

    snapshots = []

    if "cn_down" in sources:
        snapshots.append(fetch_cn_down(date))

    if "cfd" in sources:
        snapshots.append(fetch_cfd(date))

    if "downmall" in sources:
        snapshots.append(fetch_downmall(date))

    # 合并数据
    merged = DataMerger.merge(snapshots)

    # 计算涨跌幅
    enrich_with_fluctuation(merged)

    # 计算质量指标
    merged.quality = DataValidator.validate_snapshot(merged)

    print(f"\n{'='*50}")
    print(f"  合并结果")
    print(f"{'='*50}")
    print(f"  SKU 数量: {len(merged.entries)}")
    print(f"  冲突数量: {len(merged.conflicts)}")
    print(f"  质量评分: {merged.quality.overall_score}")
    print(f"  - 完整性: {merged.quality.completeness:.0%}")
    print(f"  - 一致性: {merged.quality.consistency:.0%}")
    print(f"  - 准确性: {merged.quality.accuracy:.0%}")

    return merged


def save_unified_data(snapshot: DailyPriceSnapshot, output_dir: str = None, save_to_sqlite: bool = True):
    """保存统一格式数据"""
    if output_dir is None:
        output_dir = DATA_DIR

    os.makedirs(output_dir, exist_ok=True)

    # 保存到 SQLite（优先）
    if save_to_sqlite:
        prices_to_save = []
        for sku, entry in snapshot.entries.items():
            prices_to_save.append({
                'date': entry.date,
                'sku': entry.sku,
                'standard': entry.standard,
                'featherType': entry.feather_type,
                'specification': entry.specification,
                'unitPrice': entry.unit_price,
                'ourPrice': entry.our_price,
                'algorithm': entry.algorithm,
                'sourceCount': entry.source_count,
                'sevenDayFluctuation': entry.seven_day_fluctuation,
                'comparedLastYear': entry.compared_last_year,
                'source': entry.source,
            })
        if prices_to_save:
            insert_prices_batch(prices_to_save)
            print(f"  ✓ 已保存 {len(prices_to_save)} 条到 SQLite")

    # 保存完整快照（JSON 备份）
    output_path = os.path.join(output_dir, f"{snapshot.date}.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(snapshot.to_dict(), f, ensure_ascii=False, indent=2)

    print(f"\n  ✓ 已保存到 {output_path}")

    # 保存简化版本（供前端使用）
    simple_data = {
        "date": snapshot.date,
        "sources": snapshot.sources,
        "quality": vars(snapshot.quality),
        "entries": {}
    }

    for sku, entry in snapshot.entries.items():
        simple_data["entries"][sku] = {
            "standard": entry.standard,
            "featherType": entry.feather_type,
            "specification": entry.specification,
            "unitPrice": entry.unit_price,
            "price": entry.price,
            # 我们的报价（核心）
            "ourPrice": entry.our_price,
            "algorithm": entry.algorithm,
            "sourceCount": entry.source_count,
            "sourcePrices": {k: v.to_dict() for k, v in entry.source_prices.items()},
            "sevenDayFluctuation": entry.seven_day_fluctuation,
            "comparedLastYear": entry.compared_last_year,
            "source": entry.source,
        }

    simple_path = os.path.join(output_dir, f"{snapshot.date}_simple.json")
    with open(simple_path, "w", encoding="utf-8") as f:
        json.dump(simple_data, f, ensure_ascii=False, indent=2)

    return output_path


# ═══════════════════════════════════════════════════════════════
# 命令行入口
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="统一数据采集器")
    parser.add_argument("command", choices=["fetch", "test", "init"],
                        help="命令: fetch=采集当日, test=测试, init=初始化")
    parser.add_argument("--date", help="指定日期 (YYYY-MM-DD)")
    parser.add_argument("--sources", help="数据源 (逗号分隔)")

    args = parser.parse_args()

    if args.command == "test":
        # 测试模式
        date = args.date or datetime.now().strftime("%Y-%m-%d")
        snapshot = fetch_all_sources(date)
        save_unified_data(snapshot)

    elif args.command == "fetch":
        # 采集当日数据
        date = args.date or datetime.now().strftime("%Y-%m-%d")
        sources = args.sources.split(",") if args.sources else None
        snapshot = fetch_all_sources(date, sources)
        save_unified_data(snapshot)

    elif args.command == "init":
        # 初始化：采集最近30天
        end_date = datetime.now()
        for i in range(30):
            date = (end_date - timedelta(days=i)).strftime("%Y-%m-%d")
            print(f"\n采集 {date}...")
            snapshot = fetch_all_sources(date, ["cn_down"])  # 仅 cn_down
            if snapshot.entries:
                save_unified_data(snapshot)
            time.sleep(1)
