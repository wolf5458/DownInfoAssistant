#!/usr/bin/env python3
"""
全量历史数据补全 — 羽绒金网作为主力源，覆盖全部标准/品类/规格

数据准确性保证：
1. 严格走 data_model.py 的转换器（CNDownConverter），不手动构造 SKU
2. 每条数据入库前经过 DataValidator 校验
3. 入库走统一入口 save_unified_data → insert_prices_batch
4. 补全后执行完整的数据一致性检查
"""

import sys
import os
import time
import sqlite3
from datetime import datetime, timedelta

# ── 路径 ──
_BACKEND = os.path.dirname(os.path.abspath(__file__))
_PROJECT = os.path.dirname(_BACKEND)
sys.path.insert(0, _BACKEND)
sys.path.insert(0, _PROJECT)

from unified_fetcher import fetch_all_sources, save_unified_data
from data_model import (
    STANDARD_NAMES, FEATHER_TYPE_NAMES, FEATHER_TYPE_ALIASES, STANDARD_ALIASES,
    DataValidator, PriceCalculator, generate_sku, parse_sku,
)
from database import insert_prices_batch, get_prices_by_date

# ── 范围 ──
START_DATE = datetime(2026, 3, 1)
END_DATE = datetime(2026, 6, 2)
SOURCES = ["cn_down", "cfd", "downmall"]

DB_PATH = os.path.join(_BACKEND, "data", "downinfo.db")


RAW_DOWN_STANDARDS = {"RD", "RF"}


def get_existing_dates():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT date FROM prices ORDER BY date")
    dates = {row[0] for row in cur.fetchall()}
    conn.close()
    return dates


def generate_trading_dates(start, end):
    dates = []
    current = start
    while current <= end:
        if current.weekday() < 5:
            dates.append(current.strftime("%Y-%m-%d"))
        current += timedelta(days=1)
    return dates


def verify_data_accuracy(date: str) -> dict:
    """
    验证补全数据的准确性。
    检查点：
    1. 标准 SKU 记录: Standard ∈ {GB, FB, QB, EN, US, JP}, FeatherType ∈ {WD, GD, WG, GG}, Spec ∈ [50, 95]
    2. 原料绒/原料毛 (downmall 特有): Standard ∈ {RD, RF}, feather_type = 产区名, spec = 0
    3. 价格在合理范围 [100, 2000] 元/kg (标准品); 原料绒/毛无严格上限但不应为负
    4. 无重复 SKU
    """
    from data_model import STANDARD_NAMES, FEATHER_TYPE_NAMES
    RAW_DOWN_STANDARDS = {"RD", "RF"}

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    known_standards = set(STANDARD_NAMES.keys()) | RAW_DOWN_STANDARDS
    known_feathers = set(FEATHER_TYPE_NAMES.keys())
    valid_specs = {50, 60, 70, 80, 85, 90, 95, 100}

    errors = []

    # 获取当日所有记录
    cur.execute(
        "SELECT sku, standard, feather_type, specification, unit_price, source FROM prices WHERE date = ?",
        (date,)
    )
    rows = cur.fetchall()

    seen_skus = set()
    for sku, standard, feather, spec, price, source in rows:
        # 使用 (sku, source) 对去重，因为同一 SKU 可从多数据源入录（如 cn_down + weighted）
        sku_source = (sku, source)
        # SKU 格式
        if not sku or "-" not in sku:
            errors.append(f"SKU格式错误: {sku}")
            continue

        parts = sku.split("-")
        if len(parts) != 3:
            errors.append(f"SKU段数错误: {sku} (期望3段)")
            continue

        std, ft, spec_str = parts
        try:
            spec_val = int(spec_str)
        except ValueError:
            errors.append(f"SKU规格非数字: {sku}")
            continue

        # 标准校验
        if std not in known_standards:
            errors.append(f"未知标准: '{std}' in SKU {sku}")

        # 原料绒/原料毛 (RD/RF): 只检查价格不为负
        if std in RAW_DOWN_STANDARDS:
            if price is None or price < 0:
                errors.append(f"价格异常: {price} 元/kg in SKU {sku}")
            if spec_val != 0:
                errors.append(f"原料绒/毛规格应为0: {spec_val} in {sku}")
            if not ft:
                errors.append(f"原料绒/毛缺少产区: {sku}")
            # 重复 SKU（同一 SKU + 同一来源只允许出现一次）
            if sku_source in seen_skus:
                errors.append(f"重复SKU: {sku} (source={source})")
            seen_skus.add(sku_source)
            continue

        # 标准品类校验 (仅标准 SKU)
        if ft not in known_feathers:
            errors.append(f"未知品类: '{ft}' in SKU {sku}")

        if spec_val not in valid_specs:
            errors.append(f"规格异常: {spec_val}% in SKU {sku}")

        # 价格校验
        if price is None or price <= 0 or price > 2000:
            errors.append(f"价格异常: {price} 元/kg in SKU {sku}")

        # 重复 SKU（同一 SKU + 同一来源只允许出现一次）
        if sku_source in seen_skus:
            errors.append(f"重复SKU: {sku} (source={source})")
        seen_skus.add(sku_source)

    conn.close()

    return {
        "total_records": len(rows),
        "unique_skus": len(seen_skus),
        "errors": errors,
        "valid": len(errors) == 0,
    }


def main():
    print("=" * 65)
    print("  全量历史数据补全")
    print(f"  范围: {START_DATE.strftime('%Y-%m-%d')} ~ {END_DATE.strftime('%Y-%m-%d')}")
    print(f"  数据源: {', '.join(SOURCES)}")
    print("=" * 65)

    existing = get_existing_dates()
    print(f"\n  已有 {len(existing)} 天: {sorted(existing)[:3]} ... {sorted(existing)[-3:]}\n")

    all_dates = generate_trading_dates(START_DATE, END_DATE)
    to_fetch = [d for d in all_dates if d not in existing]

    print(f"  需补全: {len(to_fetch)} / {len(all_dates)} 天\n")

    success = 0
    failed = 0
    validation_errors = 0
    error_list = []

    for i, date in enumerate(to_fetch, 1):
        print(f"  [{i:3d}/{len(to_fetch)}] {date} ...", end=" ", flush=True)

        try:
            # 采集 + 转换 + 合并 + 入库
            snapshot = fetch_all_sources(date, SOURCES)
            if not snapshot.entries:
                print("⚠ 无数据")
                failed += 1
                error_list.append(f"{date}: 无数据")
                continue

            save_unified_data(snapshot)

            # 准确性验证
            v = verify_data_accuracy(date)
            if v["valid"]:
                source_counts = {}
                for src in SOURCES:
                    conn = sqlite3.connect(DB_PATH)
                    cur = conn.cursor()
                    cur.execute("SELECT COUNT(*) FROM prices WHERE date = ? AND source = ?", (date, src))
                    source_counts[src] = cur.fetchone()[0]
                    conn.close()
                count_str = " + ".join(f"{src}={c}" for src, c in source_counts.items())
                print(f"✓ {v['unique_skus']} SKUs ({count_str})")
                success += 1
            else:
                print(f"✗ 校验失败: {len(v['errors'])} 个错误")
                for e in v["errors"][:3]:
                    print(f"    → {e}")
                validation_errors += 1
                error_list.append(f"{date}: {len(v['errors'])} 校验错误")

        except Exception as e:
            print(f"✗ {e}")
            failed += 1
            error_list.append(f"{date}: {e}")

        if i < len(to_fetch):
            time.sleep(0.3)

    # ── 最终验证 ──
    print("\n" + "=" * 65)
    print("  最终数据验证")
    print("=" * 65)

    final_existing = get_existing_dates()
    total_trading = len(all_dates)
    coverage = len(final_existing) / total_trading * 100

    print(f"\n  交易日总数: {total_trading}")
    print(f"  已入库天数: {len(final_existing)}")
    print(f"  覆盖率:     {coverage:.1f}%")

    # 检查全量数据的标准/品类/规格覆盖
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 只看最新一天，看标准覆盖
    latest = sorted(final_existing)[-1] if final_existing else ""
    if latest:
        cur.execute(
            "SELECT DISTINCT standard FROM prices WHERE date = ? ORDER BY standard",
            (latest,)
        )
        standards_today = [row[0] for row in cur.fetchall()]
        print(f"\n  最新一天({latest}) 标准覆盖:")
        for s in standards_today:
            cur.execute("SELECT COUNT(*) FROM prices WHERE date = ? AND standard = ?", (latest, s))
            cnt = cur.fetchone()[0]
            print(f"    {STANDARD_NAMES.get(s, s)}({s}): {cnt} SKUs")

        cur.execute(
            "SELECT COUNT(DISTINCT sku) FROM prices WHERE date = ?",
            (latest,)
        )
        total_sku = cur.fetchone()[0]
        print(f"  最新一天总SKU数: {total_sku}")

        # 检查是否有未知标准/品类
        cur.execute(
            "SELECT DISTINCT standard FROM prices ORDER BY standard"
        )
        all_standards_in_db = {row[0] for row in cur.fetchall()}
        known_stds = set(STANDARD_NAMES.keys()) | set(RAW_DOWN_STANDARDS)
        unknown_stds = all_standards_in_db - known_stds
        if unknown_stds:
            print(f"\n  ⚠ 发现未知标准: {unknown_stds}")
        else:
            print(f"\n  ✓ 所有标准名称合法: {sorted(all_standards_in_db)}")

    conn.close()

    # ── 汇总 ──
    print("\n" + "=" * 65)
    print(f"  结果: 成功 {success} | 失败 {failed} | 校验错误 {validation_errors}")
    if error_list:
        print("  失败/错误日期:")
        for e in error_list:
            print(f"    • {e}")

    if failed == 0 and validation_errors == 0:
        print("\n  🎉 全部完成！数据完整性和准确性校验通过")
    return 0 if (failed + validation_errors) == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
