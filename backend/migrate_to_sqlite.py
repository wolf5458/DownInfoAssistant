#!/usr/bin/env python3
"""
JSON 数据迁移脚本
将现有 JSON 数据导入 SQLite 数据库
"""

import os
import sys
import json
import glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import insert_prices_batch, get_latest_date

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def migrate_prices():
    """迁移行情数据"""
    print("迁移行情数据到 SQLite...")

    # 查找所有 simple.json 文件
    pattern = os.path.join(DATA_DIR, "*_simple.json")
    files = sorted(glob.glob(pattern), reverse=True)

    total = 0
    for filepath in files:
        filename = os.path.basename(filepath)
        date = filename.replace("_simple.json", "")

        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        entries = data.get("entries", {})
        if not entries:
            continue

        prices = []
        for sku, entry in entries.items():
            prices.append({
                'date': date,
                'sku': sku,
                'standard': entry.get('standard', ''),
                'featherType': entry.get('featherType', ''),
                'specification': entry.get('specification', 0),
                'unitPrice': entry.get('unitPrice', 0),
                'ourPrice': entry.get('ourPrice') or entry.get('unitPrice', 0),
                'algorithm': entry.get('algorithm', 'single_source'),
                'sourceCount': entry.get('sourceCount', 1),
                'sevenDayFluctuation': entry.get('sevenDayFluctuation', 0),
                'source': entry.get('source', ''),
            })

        if prices:
            insert_prices_batch(prices)
            print(f"  ✓ {date}: {len(prices)} 条")
            total += len(prices)

    print(f"\n共迁移 {total} 条行情数据")
    print(f"最新日期: {get_latest_date()}")


def main():
    migrate_prices()


if __name__ == "__main__":
    main()
