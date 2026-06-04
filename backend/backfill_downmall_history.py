#!/usr/bin/env python3
"""
唐贸羽绒城历史数据补全

将 downmall 的全部历史数据（成品绒 + 原料绒 + 原料毛）保存到数据库。
解决 unified_fetcher.py 只保存最新一天数据的问题。
"""

import sys
import os
import sqlite3
from datetime import datetime, timedelta

# 路径设置
_BACKEND = os.path.dirname(os.path.abspath(__file__))
_PROJECT = os.path.dirname(_BACKEND)
sys.path.insert(0, _BACKEND)
sys.path.insert(0, _PROJECT)

from database import get_connection, init_db
from data_model import STANDARD_NAMES, FEATHER_TYPE_NAMES, STANDARD_ALIASES, FEATHER_TYPE_ALIASES, generate_sku

DB_PATH = os.path.join(_BACKEND, "data", "downinfo.db")

# 标准名称到代码的反向映射
STD_NAME_TO_CODE = {
    "服装标": "FB",
    "国标": "GB",
    "寝具标": "QB",
    "欧标": "EN",
    "美标": "US",
    "日标": "JP",
    "原料绒": "RD",
    "原料毛": "RF",
}

# 品类名称到代码的反向映射
FEATHER_NAME_TO_CODE = {
    "白鸭绒": "WD",
    "灰鸭绒": "GD",
    "白鹅绒": "WG",
    "灰鹅绒": "GG",
}


def save_downmall_history(days: int = 180):
    """
    保存唐贸羽绒城的全部历史数据到数据库

    Args:
        days: 保存最近 N 天的数据（默认 180 天）
    """
    import downmall_fetcher as dm

    print("=" * 60)
    print("  唐贸羽绒城历史数据补全")
    print(f"  目标: 最近 {days} 天")
    print("=" * 60)

    # 获取全部历史数据
    print("\n→ 获取历史数据...")
    history = dm.fetch_all_history()

    if history.get("status") != "success":
        print("✗ 获取历史数据失败")
        return False

    date_series = history.get("date_series", [])
    if not date_series:
        print("✗ 日期序列为空")
        return False

    # 计算日期范围
    cutoff_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    valid_dates = [d for d in date_series if d >= cutoff_date]

    print(f"  日期范围: {valid_dates[0]} ~ {valid_dates[-1]}")
    print(f"  有效日期: {len(valid_dates)} 天")

    # 初始化数据库
    init_db()

    # 统计
    stats = {
        "finished": 0,  # 成品绒
        "raw_down": 0,  # 原料绒
        "raw_feather": 0,  # 原料毛
        "skipped": 0,
    }

    with get_connection() as conn:
        cursor = conn.cursor()

        # ═══════════════════════════════════════════════════════════════
        # 1. 成品绒历史数据
        # ═══════════════════════════════════════════════════════════════
        print("\n→ 处理成品绒历史数据...")
        for uk, series in history.get("history", {}).items():
            # uk 格式: "服装标-白鸭绒-70%"
            parts = uk.split("-")
            if len(parts) < 3:
                continue

            std_name = parts[0]
            feather_name = parts[1]
            spec_str = parts[2].replace("%", "")

            standard = STD_NAME_TO_CODE.get(std_name, "FB")
            feather_type = FEATHER_NAME_TO_CODE.get(feather_name, "WD")
            try:
                spec = int(spec_str)
            except ValueError:
                continue

            sku = f"{standard}-{feather_type}-{spec}"

            for point in series:
                date = point.get("date")
                if date not in valid_dates:
                    continue

                unit_price = point.get("unitPrice")
                if not unit_price or unit_price <= 0:
                    continue

                # 插入或更新
                try:
                    cursor.execute("""
                        INSERT OR REPLACE INTO prices
                        (date, sku, standard, feather_type, specification, unit_price, source)
                        VALUES (?, ?, ?, ?, ?, ?, 'downmall')
                    """, (date, sku, standard, feather_type, spec, unit_price))
                    stats["finished"] += 1
                except Exception as e:
                    stats["skipped"] += 1

        # ═══════════════════════════════════════════════════════════════
        # 2. 原料绒历史数据
        # ═══════════════════════════════════════════════════════════════
        print("→ 处理原料绒历史数据...")
        for uk, series in history.get("raw_down", {}).items():
            # uk 格式: "原料绒-台前"
            parts = uk.split("-")
            if len(parts) < 2:
                continue

            std_name = parts[0]
            region = parts[1]

            standard = "RD"  # 原料绒
            sku = f"{standard}-{region}-0"

            for point in series:
                date = point.get("date")
                if date not in valid_dates:
                    continue

                unit_price = point.get("unitPrice")
                if not unit_price or unit_price <= 0:
                    continue

                try:
                    cursor.execute("""
                        INSERT OR REPLACE INTO prices
                        (date, sku, standard, feather_type, specification, unit_price, source)
                        VALUES (?, ?, ?, ?, 0, ?, 'downmall')
                    """, (date, sku, standard, region, unit_price))
                    stats["raw_down"] += 1
                except Exception as e:
                    stats["skipped"] += 1

        # ═══════════════════════════════════════════════════════════════
        # 3. 原料毛历史数据
        # ═══════════════════════════════════════════════════════════════
        print("→ 处理原料毛历史数据...")
        for uk, series in history.get("raw_feather", {}).items():
            # uk 格式: "原料毛-山东"
            parts = uk.split("-")
            if len(parts) < 2:
                continue

            std_name = parts[0]
            region = parts[1]

            standard = "RF"  # 原料毛
            sku = f"{standard}-{region}-0"

            for point in series:
                date = point.get("date")
                if date not in valid_dates:
                    continue

                unit_price = point.get("unitPrice")
                if not unit_price or unit_price <= 0:
                    continue

                try:
                    cursor.execute("""
                        INSERT OR REPLACE INTO prices
                        (date, sku, standard, feather_type, specification, unit_price, source)
                        VALUES (?, ?, ?, ?, 0, ?, 'downmall')
                    """, (date, sku, standard, region, unit_price))
                    stats["raw_feather"] += 1
                except Exception as e:
                    stats["skipped"] += 1

        conn.commit()

    # 输出统计
    print("\n" + "=" * 60)
    print("  补全结果")
    print("=" * 60)
    print(f"  成品绒: {stats['finished']} 条")
    print(f"  原料绒: {stats['raw_down']} 条")
    print(f"  原料毛: {stats['raw_feather']} 条")
    print(f"  跳过:   {stats['skipped']} 条")
    print(f"  总计:   {sum(stats.values())} 条")

    return True


def verify_downmall_data():
    """验证 downmall 数据的准确性"""
    print("\n" + "=" * 60)
    print("  数据验证")
    print("=" * 60)

    with get_connection() as conn:
        cursor = conn.cursor()

        # 检查成品绒
        cursor.execute("""
            SELECT standard, feather_type, specification, COUNT(*) as count,
                   MIN(date) as earliest, MAX(date) as latest
            FROM prices
            WHERE source = 'downmall' AND standard NOT IN ('RD', 'RF')
            GROUP BY standard, feather_type, specification
            ORDER BY standard, feather_type, specification
        """)
        print("\n成品绒数据:")
        for row in cursor.fetchall():
            std = STANDARD_NAMES.get(row[0], row[0])
            ft = FEATHER_TYPE_NAMES.get(row[1], row[1])
            print(f"  {std}-{ft}-{row[2]}%: {row[3]} 条 ({row[4]} ~ {row[5]})")

        # 检查原料绒
        cursor.execute("""
            SELECT feather_type, COUNT(*) as count,
                   MIN(date) as earliest, MAX(date) as latest
            FROM prices
            WHERE standard = 'RD'
            GROUP BY feather_type
            ORDER BY feather_type
        """)
        print("\n原料绒数据:")
        for row in cursor.fetchall():
            print(f"  台前/{row[0]}: {row[1]} 条 ({row[2]} ~ {row[3]})")

        # 检查原料毛
        cursor.execute("""
            SELECT feather_type, COUNT(*) as count,
                   MIN(date) as earliest, MAX(date) as latest
            FROM prices
            WHERE standard = 'RF'
            GROUP BY feather_type
            ORDER BY feather_type
        """)
        print("\n原料毛数据:")
        for row in cursor.fetchall():
            print(f"  {row[0]}: {row[1]} 条 ({row[2]} ~ {row[3]})")

        # 总体统计
        cursor.execute("""
            SELECT COUNT(DISTINCT date) as dates,
                   COUNT(*) as total
            FROM prices WHERE source = 'downmall'
        """)
        row = cursor.fetchone()
        print(f"\nDownmall 总计: {row[0]} 天, {row[1]} 条记录")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="唐贸羽绒城历史数据补全")
    parser.add_argument("--days", type=int, default=180, help="保存最近 N 天的数据")
    parser.add_argument("--verify", action="store_true", help="仅验证数据")
    args = parser.parse_args()

    if args.verify:
        verify_downmall_data()
    else:
        save_downmall_history(args.days)
        verify_downmall_data()
