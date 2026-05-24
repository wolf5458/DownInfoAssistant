#!/usr/bin/env python3
"""
数据导出脚本
将 SQLite 数据导出为前端静态 JSON 文件

用途：
- 开发模式：前端直接读取静态 JSON
- 生产模式：可定期运行此脚本更新数据
"""

import os
import sys
import json
from datetime import datetime

# 添加后端目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import (
    get_latest_date,
    get_available_dates,
    get_prices_by_date,
    get_prices_by_sku,
    get_news,
    get_knowledge,
)

# 输出目录
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FRONTEND_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "frontend", "public", "data"
)


def export_price_data():
    """导出行情数据"""
    print("\n导出行情数据...")

    latest_date = get_latest_date()
    if not latest_date:
        print("  无行情数据")
        return

    # 获取可用日期
    dates = get_available_dates(limit=30)
    print(f"  可用日期: {len(dates)} 天")

    # 导出最新一天的完整数据
    prices = get_prices_by_date(latest_date)

    entries = {}
    for p in prices:
        sku = p['sku']
        entries[sku] = {
            "standard": p['standard'],
            "featherType": p['feather_type'],
            "specification": p['specification'],
            "unitPrice": p['unit_price'],
            "price": round(p['unit_price'] * 10, 2),  # 万元/吨
            "ourPrice": p.get('our_price') or p['unit_price'],
            "algorithm": p.get('algorithm', 'single_source'),
            "sourceCount": p.get('source_count', 1),
            "sourcePrices": {},  # 简化版不包含
            "sevenDayFluctuation": p.get('fluctuation', 0),
        }

    output = {
        "date": latest_date,
        "sources": ["cn_down", "cfd", "downmall"],
        "quality": {"overall_score": 95},
        "entries": entries
    }

    # 保存到后端数据目录
    output_path = os.path.join(OUTPUT_DIR, f"{latest_date}_simple.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"  ✓ 后端: {output_path}")

    # 复制到前端数据目录
    os.makedirs(FRONTEND_DATA_DIR, exist_ok=True)
    frontend_path = os.path.join(FRONTEND_DATA_DIR, f"{latest_date}_simple.json")
    with open(frontend_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"  ✓ 前端: {frontend_path}")

    # 更新 latest.json（前端快速获取最新数据）
    latest_path = os.path.join(FRONTEND_DATA_DIR, "latest.json")
    with open(latest_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"  ✓ 最新数据: {latest_path}")

    return latest_date


def export_news_data():
    """导出新闻数据"""
    print("\n导出新闻数据...")

    news = get_news(limit=50)
    if not news:
        print("  无新闻数据")
        return

    items = []
    for n in news:
        tags = n.get('tags', '[]')
        if isinstance(tags, str):
            try:
                tags = json.loads(tags)
            except:
                tags = []

        items.append({
            "id": str(n['id']),
            "title": n['title'],
            "excerpt": n.get('excerpt', ''),
            "category": n.get('category', '行业动态'),
            "source": n.get('source', ''),
            "url": n.get('source_url', ''),
            "publishedAt": n.get('published_at', ''),
            "tags": tags,
        })

    output = {
        "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(items),
        "items": items
    }

    # 后端
    output_path = os.path.join(OUTPUT_DIR, "news.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"  ✓ 后端: {output_path}")

    # 前端
    os.makedirs(FRONTEND_DATA_DIR, exist_ok=True)
    frontend_path = os.path.join(FRONTEND_DATA_DIR, "news.json")
    with open(frontend_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"  ✓ 前端: {frontend_path}")

    return len(items)


def export_knowledge_data():
    """导出知识数据"""
    print("\n导出知识数据...")

    knowledge = get_knowledge(limit=100)
    if not knowledge:
        print("  无知识数据")
        return

    items = []
    for k in knowledge:
        tags = k.get('tags', '[]')
        if isinstance(tags, str):
            try:
                tags = json.loads(tags)
            except:
                tags = []

        items.append({
            "id": str(k['id']),
            "title": k['title'],
            "content": k.get('content', ''),
            "category": k.get('category', ''),
            "tags": tags,
            "source": k.get('source', ''),
            "updatedAt": k.get('updated_at', ''),
        })

    output = {
        "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(items),
        "items": items
    }

    # 后端
    output_path = os.path.join(OUTPUT_DIR, "knowledge.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"  ✓ 后端: {output_path}")

    # 前端
    os.makedirs(FRONTEND_DATA_DIR, exist_ok=True)
    frontend_path = os.path.join(FRONTEND_DATA_DIR, "knowledge.json")
    with open(frontend_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"  ✓ 前端: {frontend_path}")

    return len(items)


def main():
    """导出所有数据"""
    print("=" * 50)
    print("数据导出")
    print(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 50)

    # 导出行情
    latest_date = export_price_data()

    # 导出新闻
    news_count = export_news_data()

    # 导出知识
    knowledge_count = export_knowledge_data()

    print("\n" + "=" * 50)
    print("导出完成")
    print(f"  行情日期: {latest_date or '无'}")
    print(f"  新闻条数: {news_count or 0}")
    print(f"  知识条数: {knowledge_count or 0}")
    print("=" * 50)


if __name__ == "__main__":
    main()
