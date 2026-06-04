#!/usr/bin/env python3
"""
羽绒金网历史数据回补

回补指定日期范围的 cn_down 数据到数据库。
解决数据缺失问题。
"""

import sys
import os
import time
import argparse
from datetime import datetime, timedelta

# 路径设置
_PROJECT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _PROJECT)
sys.path.insert(0, os.path.join(_PROJECT, "backend"))

import cn_down_fetcher as cnd
from database import get_connection, init_db
from data_model import STANDARD_ALIASES, FEATHER_TYPE_ALIASES, generate_sku

# 标准名称到代码的映射
STD_NAME_TO_CODE = {
    "服装标": "FB",
    "国标": "GB",
    "寝具标": "QB",
    "欧标": "EN",
    "美标": "US",
    "日标": "JP",
}

FEATHER_NAME_TO_CODE = {
    "白鸭绒": "WD",
    "灰鸭绒": "GD",
    "白鹅绒": "WG",
    "灰鹅绒": "GG",
}


def backfill_cn_down(start_date: str, end_date: str, batch_size: int = 10):
    """
    回补 cn_down 历史数据

    Args:
        start_date: 开始日期 (YYYY-MM-DD)
        end_date: 结束日期 (YYYY-MM-DD)
        batch_size: 每批处理的天数
    """
    print("=" * 60)
    print("  羽绒金网历史数据回补")
    print(f"  日期范围: {start_date} ~ {end_date}")
    print("=" * 60)

    # 初始化数据库
    init_db()

    # 获取标准列表
    standards = cnd.get_standards()
    if not standards:
        print("✗ 无法获取标准列表")
        return False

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

    print(f"  标准映射: {len(std_map)} 个")

    # 计算日期列表
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d")
    dates = []
    d = start
    while d <= end:
        dates.append(d.strftime("%Y-%m-%d"))
        d += timedelta(days=1)

    print(f"  需要回补: {len(dates)} 天")
    print()

    # 统计
    stats = {"success": 0, "no_data": 0, "failed": 0, "total_records": 0}

    # 批量处理
    for i, date in enumerate(dates):
        try:
            result = cnd.fetch_one_day(standards, date)
            price_data = result.get("price_data", {})

            if not price_data:
                stats["no_data"] += 1
                print(f"  [{i+1}/{len(dates)}] {date}: 无数据")
                continue

            # 保存到数据库
            records = []
            for std_id, categories in price_data.items():
                if std_id not in std_map:
                    continue
                standard = std_map[std_id]
                for feather_name, items in categories.items():
                    if not isinstance(items, list):
                        continue
                    feather_type = FEATHER_NAME_TO_CODE.get(feather_name, "WD")
                    for item in items:
                        spec = int(float(item.get("specification", 0)))
                        sku = f"{standard}-{feather_type}-{spec}"
                        unit_price = item.get("unitPrice")
                        if unit_price and unit_price > 0:
                            records.append({
                                "date": date,
                                "sku": sku,
                                "standard": standard,
                                "feather_type": feather_type,
                                "specification": spec,
                                "unit_price": unit_price,
                                "source": "cn_down",
                            })

            if records:
                with get_connection() as conn:
                    cursor = conn.cursor()
                    for r in records:
                        try:
                            cursor.execute("""
                                INSERT OR REPLACE INTO prices
                                (date, sku, standard, feather_type, specification, unit_price, source)
                                VALUES (?, ?, ?, ?, ?, ?, ?)
                            """, (r["date"], r["sku"], r["standard"], r["feather_type"],
                                  r["specification"], r["unit_price"], r["source"]))
                        except Exception:
                            pass
                    conn.commit()

                stats["success"] += 1
                stats["total_records"] += len(records)
                print(f"  [{i+1}/{len(dates)}] {date}: ✓ {len(records)} 条")
            else:
                stats["no_data"] += 1
                print(f"  [{i+1}/{len(dates)}] {date}: 无有效数据")

            time.sleep(0.3)

        except Exception as e:
            stats["failed"] += 1
            print(f"  [{i+1}/{len(dates)}] {date}: ✗ {e}")
            time.sleep(1)

    # 输出统计
    print()
    print("=" * 60)
    print("  回补结果")
    print("=" * 60)
    print(f"  成功: {stats['success']} 天")
    print(f"  无数据: {stats['no_data']} 天")
    print(f"  失败: {stats['failed']} 天")
    print(f"  总记录: {stats['total_records']} 条")

    return stats["success"] > 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="羽绒金网历史数据回补")
    parser.add_argument("--start", default="2026-04-09", help="开始日期")
    parser.add_argument("--end", default=None, help="结束日期（默认今天）")
    args = parser.parse_args()

    end_date = args.end or datetime.now().strftime("%Y-%m-%d")
    backfill_cn_down(args.start, end_date)
