#!/usr/bin/env python3
"""补全历史行情数据 — 从羽绒金网拉取缺失交易日"""

import sys
import os
import time
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from unified_fetcher import fetch_all_sources, save_unified_data
from database import get_latest_date, insert_prices_batch

START_DATE = datetime(2026, 3, 1)
END_DATE = datetime(2026, 6, 2)
SOURCES = ["cn_down"]


def get_existing_dates():
    """获取数据库中已有的日期"""
    import sqlite3
    db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "downinfo.db")
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT date FROM prices ORDER BY date")
    dates = {row[0] for row in cur.fetchall()}
    conn.close()
    return dates


def generate_trading_dates(start, end):
    """生成工作日日期列表（跳过周末）"""
    dates = []
    current = start
    while current <= end:
        if current.weekday() < 5:
            dates.append(current.strftime("%Y-%m-%d"))
        current += timedelta(days=1)
    return dates


def main():
    print("=" * 60)
    print("  历史数据补全")
    print(f"  范围: {START_DATE.strftime('%Y-%m-%d')} ~ {END_DATE.strftime('%Y-%m-%d')}")
    print("=" * 60)

    existing = get_existing_dates()
    print(f"  已有 {len(existing)} 天数据: {sorted(existing)[:3]}...{sorted(existing)[-3:]}")

    all_dates = generate_trading_dates(START_DATE, END_DATE)
    to_fetch = [d for d in all_dates if d not in existing]

    print(f"  需补全 {len(to_fetch)} 天")
    print()

    success = 0
    failed = 0
    errors = []

    for i, date in enumerate(to_fetch, 1):
        print(f"  [{i}/{len(to_fetch)}] {date}...", end=" ", flush=True)
        try:
            snapshot = fetch_all_sources(date, SOURCES)
            if snapshot.entries:
                save_unified_data(snapshot)
                success += 1
                print(f"✓ {len(snapshot.entries)} SKUs")
            else:
                print("⚠ 无数据")
                failed += 1
                errors.append(f"{date}: 无数据")
        except Exception as e:
            print(f"✗ {e}")
            failed += 1
            errors.append(f"{date}: {e}")

        # 避免请求过快
        if i < len(to_fetch):
            time.sleep(0.5)

    print()
    print("=" * 60)
    print(f"  结果: 成功 {success}, 失败 {failed}")
    if errors:
        print("  失败日期:")
        for e in errors:
            print(f"    {e}")

    # 验证最终数据
    final_existing = get_existing_dates()
    print(f"\n  数据库最终: {len(final_existing)} 天")
    all_dates_gen = generate_trading_dates(START_DATE, END_DATE)
    coverage = len(final_existing) / len(all_dates_gen) * 100
    print(f"  覆盖率: {coverage:.1f}% ({len(final_existing)}/{len(all_dates_gen)})")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
