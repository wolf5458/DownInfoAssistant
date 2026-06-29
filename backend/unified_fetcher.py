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
from database import (
    insert_prices_batch, get_prices_by_date, get_latest_date,
    get_price_for_fluctuation, update_fluctuation
)

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


# ═══════════════════════════════════════════════════════════════
# 日期约束策略
# ═══════════════════════════════════════════════════════════════

def constrain_date_to_today(source_date: str, today: str = None) -> str:
    """
    将源头数据日期约束为不超过今天

    唐贸羽绒城、中国羽绒信息网等周更数据源可能提前给出未来日期的数据，
    但对用户展示时，数据日期不能超过今天。

    Args:
        source_date: 源头数据日期 (YYYY-MM-DD)
        today: 今天的日期，默认为当前日期

    Returns:
        约束后的日期（不超过今天）
    """
    if today is None:
        today = datetime.now().strftime("%Y-%m-%d")

    if source_date > today:
        return today
    return source_date


def get_effective_date_for_source(source: str, source_date: str, today: str = None) -> str:
    """
    根据数据源类型获取有效日期

    - cn_down: 每日更新，使用原始日期（不超过今天）
    - cfd: 每周更新，约束到今天
    - downmall: 每周更新，约束到今天

    Args:
        source: 数据源名称
        source_date: 源头数据日期
        today: 今天的日期

    Returns:
        有效日期
    """
    return constrain_date_to_today(source_date, today)


def choose_source_date(requested_date: str, source_date: str) -> str:
    """Use the source's latest available date when the requested date has no data yet."""
    if not source_date:
        return requested_date
    return source_date if source_date < requested_date else requested_date


# ═══════════════════════════════════════════════════════════════
# 羽绒金网采集
# ═══════════════════════════════════════════════════════════════

def fetch_cn_down(date: str) -> DailyPriceSnapshot:
    """采集羽绒金网数据，返回统一格式"""
    try:
        import cn_down_fetcher as cnd

        source_date = cnd.last_data_date()
        effective_date = choose_source_date(date, source_date)
        if effective_date != date:
            print(f"  [cn_down] 请求日期 {date} 无发布数据，使用源站最新日期 {effective_date}")

        # 获取标准列表
        standards = cnd.get_standards()
        if not standards:
            print("  [cn_down] 无标准数据")
            return DailyPriceSnapshot(date=effective_date, sources=["cn_down"])

        # 构建标准映射
        std_map = {}
        for s in standards:
            sid = str(s["id"])
            name = s.get("standardName", "")
            if "服装" in name or "14272" in name:
                std_map[sid] = "FB"
            elif "寝具" in name or "22853" in name or "1193" in name:
                std_map[sid] = "QB"
            elif "国标" in name or "GB/T" in name or "17685" in name:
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
        raw_data = cnd.fetch_one_day(standards, effective_date)
        snapshot = DailyPriceSnapshot(date=effective_date, sources=["cn_down"])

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
                        entry = CNDownConverter.convert(item, standard, effective_date)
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
        effective_date = constrain_date_to_today(raw_data.get("update_date", date), date)
        snapshot = DailyPriceSnapshot(date=effective_date, sources=["cfd"])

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
                    date=constrain_date_to_today(item.get("updateDate", effective_date), date),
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
    """采集唐贸羽绒城数据

    注意：唐贸羽绒城数据每周更新，可能提前给出未来日期的数据。
    所有数据日期约束为不超过传入的 date 参数（通常为今天）。
    """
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

                # 约束日期不超过今天
                effective_date = constrain_date_to_today(item.get("dataDate", date), date)

                entry = UnifiedPriceEntry(
                    sku=sku,
                    standard=standard,
                    feather_type=region,  # 产区作为featherType
                    specification=0,
                    price=item.get("price", 0),
                    unit_price=item.get("unitPrice", 0),
                    seven_day_fluctuation=item.get("sevenDayFluctuation", 0),
                    compared_last_year=item.get("comparedLastYear", 0),
                    date=effective_date,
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

                # 约束日期不超过今天
                effective_date = constrain_date_to_today(item.get("dataDate", date), date)

                entry = UnifiedPriceEntry(
                    sku=sku,
                    standard=standard,
                    feather_type=feather_type,
                    specification=spec,
                    price=item.get("price", 0),
                    unit_price=item.get("unitPrice", 0),
                    seven_day_fluctuation=item.get("sevenDayFluctuation", 0),
                    compared_last_year=item.get("comparedLastYear", 0),
                    date=effective_date,
                    source="downmall",
                )
                snapshot.entries[sku] = entry

        print(f"  ✓ [downmall] {len(snapshot.entries)} 条")
        return snapshot

    except Exception as e:
        print(f"  ✗ [downmall] 采集失败: {e}")
        return DailyPriceSnapshot(date=date, sources=["downmall"])


# ═══════════════════════════════════════════════════════════════
# 涨跌幅计算（从数据库）
# ═══════════════════════════════════════════════════════════════

def calculate_fluctuation_from_db(sku: str, source: str, current_price: float, date: str, days: int = 7) -> float:
    """
    从数据库历史数据计算涨跌幅

    Args:
        sku: SKU 编码
        source: 数据源 ('cn_down', 'cfd', 'downmall', 'weighted')
        current_price: 当前价格
        date: 当前日期
        days: 计算天数 (默认7天)

    Returns:
        涨跌幅百分比 (如 3.5 表示 3.5%)
    """
    from database import get_price_for_fluctuation

    prev_price = get_price_for_fluctuation(sku, source, date, days)
    if prev_price and prev_price > 0:
        return round(((current_price - prev_price) / prev_price) * 100, 1)
    return 0.0


def enrich_with_fluctuation(snapshot: DailyPriceSnapshot) -> None:
    """为数据添加涨跌幅信息（从数据库计算）"""
    from database import update_fluctuation

    print("  → 计算涨跌幅（从数据库）...")
    updated_count = 0

    for sku, entry in snapshot.entries.items():
        # 为每个数据源计算涨跌幅
        for src_name, src_price in entry.source_prices.items():
            if src_price.unit_price and src_price.unit_price > 0:
                fluctuation = calculate_fluctuation_from_db(
                    sku, src_name, src_price.unit_price, entry.date
                )
                if fluctuation != 0:
                    src_price.seven_day_fluctuation = fluctuation
                    updated_count += 1

        # 为我们的加权报价计算涨跌幅
        if entry.our_price and entry.our_price > 0:
            fluctuation = calculate_fluctuation_from_db(
                sku, 'weighted', entry.our_price, entry.date
            )
            entry.seven_day_fluctuation = fluctuation
            if fluctuation != 0:
                updated_count += 1

    print(f"  ✓ 更新 {updated_count} 条涨跌幅数据")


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
    """
    保存统一格式数据

    存储结构：
    - 每个源各自的记录（source='cn_down'/'cfd'/'downmall'）
    - 我们的加权报价记录（source='weighted'）

    流程：
    1. 保存数据到 SQLite
    2. 从数据库历史数据计算涨跌幅
    3. 更新数据库中的涨跌幅字段
    4. 更新 snapshot 对象的涨跌幅
    5. 保存 JSON 文件
    """
    if output_dir is None:
        output_dir = DATA_DIR

    os.makedirs(output_dir, exist_ok=True)

    # 1. 保存到 SQLite
    if save_to_sqlite:
        prices_to_save = []

        for sku, entry in snapshot.entries.items():
            # 保存各数据源的原始记录
            for src_name, src_price in entry.source_prices.items():
                if src_price.is_fallback:
                    continue
                prices_to_save.append({
                    'date': src_price.date or entry.date,
                    'sku': entry.sku,
                    'standard': entry.standard,
                    'featherType': entry.feather_type,
                    'specification': entry.specification,
                    'unitPrice': src_price.unit_price,
                    'ourPrice': None,
                    'algorithm': None,
                    'sourceCount': 1,
                    'sevenDayFluctuation': 0,  # 后续更新
                    'comparedLastYear': 0,
                    'source': src_name,
                })

            # 保存我们的加权报价记录
            if entry.our_price and entry.our_price > 0:
                prices_to_save.append({
                    'date': entry.date,
                    'sku': entry.sku,
                    'standard': entry.standard,
                    'featherType': entry.feather_type,
                    'specification': entry.specification,
                    'unitPrice': entry.our_price,
                    'ourPrice': entry.our_price,
                    'algorithm': entry.algorithm,
                    'sourceCount': entry.source_count,
                    'sevenDayFluctuation': 0,  # 后续更新
                    'comparedLastYear': entry.compared_last_year,
                    'source': 'weighted',
                })

        if prices_to_save:
            insert_prices_batch(prices_to_save)
            print(f"  ✓ 已保存 {len(prices_to_save)} 条到 SQLite")

        # 2. 从数据库计算涨跌幅并更新
        print("  → 计算涨跌幅（从数据库历史）...")
        updated_count = 0
        for sku, entry in snapshot.entries.items():
            # 为每个数据源计算涨跌幅
            for src_name, src_price in entry.source_prices.items():
                if src_price.unit_price and src_price.unit_price > 0:
                    fluctuation = calculate_fluctuation_from_db(
                        sku, src_name, src_price.unit_price, src_price.date or entry.date
                    )
                    if fluctuation != 0:
                        src_price.seven_day_fluctuation = fluctuation
                        update_fluctuation(sku, src_name, src_price.date or entry.date, fluctuation)
                        updated_count += 1

            # 为我们的加权报价计算涨跌幅
            if entry.our_price and entry.our_price > 0:
                fluctuation = calculate_fluctuation_from_db(
                    sku, 'weighted', entry.our_price, entry.date
                )
                entry.seven_day_fluctuation = fluctuation
                if fluctuation != 0:
                    update_fluctuation(sku, 'weighted', entry.date, fluctuation)
                    updated_count += 1

        print(f"  ✓ 更新 {updated_count} 条涨跌幅")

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
