"""
新闻采集器 - 行业新闻数据采集
News Fetcher - Industry News Data Collection

目前提供静态新闻数据，后续可扩展接入真实数据源：
- 中国羽绒信息网新闻
- 羽绒金网新闻
- 行业公众号 RSS
"""

import json
import os
from datetime import datetime
from typing import List, Dict, Optional

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def get_mock_news() -> List[Dict]:
    """
    获取模拟新闻数据（开发用）

    后续可替换为真实采集：
    - 中国羽绒信息网: http://www.cfd.com.cn/news/
    - 羽绒金网: https://www.cn-down.com/news/
    """
    return [
        {
            "id": "n1",
            "title": "2026年羽绒行业峰会：绿色供应链成焦点",
            "excerpt": "第十届中国羽绒行业年度峰会于杭州召开，来自全球200余家企业代表围绕可持续采购、动物福利认证及低碳加工等议题展开深入讨论。",
            "category": "行业动态",
            "source": "中国羽绒信息网",
            "publishedAt": "2026-05-22",
            "tags": ["峰会", "绿色供应链", "动物福利"],
        },
        {
            "id": "n2",
            "title": "鹅绒价格创年内新高，供给端偏紧格局延续",
            "excerpt": "受养殖端缩减及出口订单增长影响，白鹅绒95%价格突破980元/kg关口。业内人士预计短期内仍有上行空间。",
            "category": "市场分析",
            "source": "羽绒金网",
            "publishedAt": "2026-05-22",
            "tags": ["鹅绒", "价格", "市场"],
        },
        {
            "id": "n3",
            "title": "纳米级羽绒改性技术突破：保暖性提升30%",
            "excerpt": "东华大学科研团队成功研发基于原子层沉积的羽绒表面改性工艺，在不影响蓬松度的前提下将热阻提升30%。",
            "category": "科技前沿",
            "source": "纺织科技",
            "publishedAt": "2026-05-21",
            "tags": ["技术", "保暖", "科研"],
        },
        {
            "id": "n4",
            "title": "新版羽绒服装国家标准正式发布",
            "excerpt": "GB/T 14272-2026《羽绒服装》国家标准正式发布，对羽绒含量标注、检测方法等进行了重要修订。",
            "category": "政策法规",
            "source": "国家标准委",
            "publishedAt": "2026-05-21",
            "tags": ["国标", "政策", "检测"],
        },
        {
            "id": "n5",
            "title": "中国羽绒出口量同比增长15%，欧美市场需求旺盛",
            "excerpt": "据海关总署数据，2026年一季度中国羽绒及其制品出口额达12.3亿美元，同比增长15%。",
            "category": "行业动态",
            "source": "海关总署",
            "publishedAt": "2026-05-20",
            "tags": ["出口", "欧美", "增长"],
        },
    ]


def fetch_cfd_news() -> List[Dict]:
    """
    采集中国羽绒信息网新闻

    TODO: 实现真实采集
    网站结构需要分析后实现
    """
    # 暂时返回空列表，待实现
    return []


def fetch_cn_down_news() -> List[Dict]:
    """
    采集羽绒金网新闻

    TODO: 实现真实采集
    网站结构需要分析后实现
    """
    # 暂时返回空列表，待实现
    return []


def fetch_all_news() -> List[Dict]:
    """
    采集所有新闻源

    优先级：
    1. 真实采集数据（如果可用）
    2. 模拟数据（开发备用）
    """
    news = []

    # 尝试真实采集
    news.extend(fetch_cfd_news())
    news.extend(fetch_cn_down_news())

    # 如果没有真实数据，使用模拟数据
    if not news:
        news = get_mock_news()

    # 按日期排序（最新在前）
    news.sort(key=lambda x: x.get("publishedAt", ""), reverse=True)

    return news


def save_news(news: List[Dict], output_dir: str = None):
    """保存新闻数据"""
    if output_dir is None:
        output_dir = DATA_DIR

    os.makedirs(output_dir, exist_ok=True)

    output_path = os.path.join(output_dir, "news.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump({
            "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total": len(news),
            "items": news,
        }, f, ensure_ascii=False, indent=2)

    print(f"✓ 已保存 {len(news)} 条新闻到 {output_path}")
    return output_path


# ═══════════════════════════════════════════════════════════════
# 命令行入口
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="新闻采集器")
    parser.add_argument("command", choices=["fetch", "mock"], help="命令")

    args = parser.parse_args()

    if args.command == "fetch":
        news = fetch_all_news()
        save_news(news)
    elif args.command == "mock":
        news = get_mock_news()
        save_news(news)
