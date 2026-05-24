"""
羽绒行业新闻采集器 v3.0
完全复用 TrendRadar + AI 筛选

铁律：所有信息爬取必须复用 TrendRadar，不自建爬虫

数据流：
1. TrendRadar 热榜数据 → AI 筛选羽绒相关
2. TrendRadar RSS 数据 → AI 筛选羽绒相关
3. 不再自己写行业网站爬虫
"""

import os
import json
import sqlite3
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from pathlib import Path

# 添加父目录到路径
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import insert_news, get_news

# ═══════════════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════════════

# TrendRadar 路径（与 DownInfoAssistant 同级的独立项目）
TRENDRADAR_PATH = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "TrendRadar"
))

# 羽绒行业关键词（用于关键词预筛选）
DOWN_KEYWORDS = [
    "羽绒", "鹅绒", "鸭绒", "羽毛", "绒子", "蓬松度",
    "羽绒服", "羽绒被", "羽绒枕",
    "纺织", "服装", "保暖", "填充", "家纺",
    "RDS", "GB/T 14272", "绒子含量", "含绒量",
    "白鸭绒", "灰鸭绒", "白鹅绒", "灰鹅绒",
    "波司登", "鸭鸭", "雪中飞", "千仞岗", "艾莱依", "柳桥", "华英",
]

# 扩展关键词（用于 AI 筛选时扩大范围）
EXTENDED_KEYWORDS = [
    "服装", "纺织", "面料", "棉花", "纤维", "织造",
    "出口", "进口", "贸易", "供应链",
    "制造业", "工业", "生产",
    "冬天", "保暖", "御寒",
    "电商", "零售", "消费",
]

# 过滤词
FILTER_WORDS = [
    "震惊", "必看", "热搜", "网红", "直播带货",
    "八卦", "绯闻", "恋情", "分手", "结婚",
]

# ═══════════════════════════════════════════════════════════════
# TrendRadar 数据读取
# ═══════════════════════════════════════════════════════════════

def read_trendradar_news_db(date: str = None) -> List[Dict]:
    """
    从 TrendRadar 数据库读取热榜新闻

    铁律：热榜数据必须从 TrendRadar 读取，不自建爬虫
    """
    date = date or datetime.now().strftime("%Y-%m-%d")
    db_path = os.path.join(TRENDRADAR_PATH, "output", "news", f"{date}.db")

    if not os.path.exists(db_path):
        print(f"[TrendRadar] 数据库不存在: {db_path}")
        return []

    news_list = []
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("""
            SELECT title, platform_id, url, rank, first_crawl_time
            FROM news_items
            ORDER BY rank
        """)

        for row in cursor.fetchall():
            news_list.append({
                "title": row["title"],
                "source": row["platform_id"],
                "source_id": row["platform_id"],
                "url": row["url"] or "",
                "rank": row["rank"],
                "published_at": row["first_crawl_time"][:10] if row["first_crawl_time"] else date,
                "data_type": "hot_list",
            })

        conn.close()
        print(f"[TrendRadar 热榜] 读取 {len(news_list)} 条数据")

    except Exception as e:
        print(f"[TrendRadar] 读取失败: {e}")

    return news_list


def read_trendradar_rss_db(date: str = None) -> List[Dict]:
    """
    从 TrendRadar 数据库读取 RSS 新闻

    铁律：RSS 数据必须从 TrendRadar 读取，不自建爬虫
    """
    date = date or datetime.now().strftime("%Y-%m-%d")
    db_path = os.path.join(TRENDRADAR_PATH, "output", "rss", f"{date}.db")

    if not os.path.exists(db_path):
        print(f"[TrendRadar RSS] 数据库不存在: {db_path}")
        return []

    news_list = []
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("""
            SELECT title, feed_id, url, summary, published_at, first_crawl_time
            FROM rss_items
            ORDER BY published_at DESC
        """)

        for row in cursor.fetchall():
            news_list.append({
                "title": row["title"],
                "source": row["feed_id"],
                "source_id": row["feed_id"],
                "url": row["url"] or "",
                "summary": row["summary"] or "",
                "published_at": row["published_at"][:10] if row["published_at"] else date,
                "data_type": "rss",
            })

        conn.close()
        print(f"[TrendRadar RSS] 读取 {len(news_list)} 条数据")

    except Exception as e:
        print(f"[TrendRadar RSS] 读取失败: {e}")

    return news_list


def fetch_trendradar_industry_news() -> List[Dict]:
    """
    使用 TrendRadar 的行业爬虫获取行业新闻

    铁律：行业网站数据必须通过 TrendRadar 的扩展爬虫，不自建爬虫
    """
    news_list = []

    try:
        sys.path.insert(0, TRENDRADAR_PATH)
        from trendradar.crawler.industry.fetcher import IndustryFetcher

        fetcher = IndustryFetcher()
        news_list = fetcher.fetch_all()

        print(f"[TrendRadar 行业] 获取 {len(news_list)} 条行业新闻")

    except ImportError as e:
        print(f"[TrendRadar 行业] 导入失败: {e}")
    except Exception as e:
        print(f"[TrendRadar 行业] 抓取失败: {e}")

    return news_list


# ═══════════════════════════════════════════════════════════════
# AI 筛选
# ═══════════════════════════════════════════════════════════════

def filter_with_keywords(news_list: List[Dict]) -> List[Dict]:
    """关键词预筛选（快速过滤）"""
    matched = []

    for item in news_list:
        title = item.get("title", "")

        # 过滤词检查
        skip = False
        for filter_word in FILTER_WORDS:
            if filter_word in title:
                skip = True
                break
        if skip:
            continue

        # 扩展关键词匹配（先用宽松标准预筛选）
        for keyword in DOWN_KEYWORDS + EXTENDED_KEYWORDS:
            if keyword in title:
                item["matched_keyword"] = keyword
                matched.append(item)
                break

    print(f"[关键词预筛选] {len(matched)}/{len(news_list)} 条可能相关")
    return matched


def filter_with_ai(news_list: List[Dict]) -> List[Dict]:
    """
    AI 精确筛选羽绒行业相关新闻

    只保留与羽绒行业直接相关的新闻
    """
    if not news_list:
        return []

    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from ai_service import call_ai_json, is_configured

        if not is_configured():
            print("[AI 筛选] AI 未配置，使用关键词筛选结果")
            return news_list

        # 准备标题列表
        titles = [{"index": i, "title": item["title"]} for i, item in enumerate(news_list)]

        prompt = f"""你是羽绒行业专家。请从以下新闻标题中筛选出与羽绒行业**直接相关**的新闻。

筛选标准：
1. 直接涉及羽绒、鹅绒、鸭绒、羽毛原料
2. 涉及羽绒服、羽绒被等羽绒制品
3. 涉及羽绒行业标准、检测、认证
4. 涉及羽绒行业企业（波司登、鸭鸭、柳桥等）
5. 涉及羽绒价格、市场、贸易

不相关的内容（请排除）：
- 单纯的时尚服装新闻（不涉及羽绒）
- 一般的纺织新闻（不涉及羽绒）
- 与羽绒无关的消费新闻

新闻标题列表：
{json.dumps(titles, ensure_ascii=False, indent=2)}

请返回 JSON 格式：
{{"relevant_indices": [相关新闻的 index 列表]}}

只返回 JSON。"""

        result = call_ai_json(prompt, temperature=0.1, max_tokens=500)

        if result and "relevant_indices" in result:
            relevant_indices = set(result["relevant_indices"])
            filtered = [item for i, item in enumerate(news_list) if i in relevant_indices]
            print(f"[AI 筛选] {len(filtered)}/{len(news_list)} 条与羽绒行业相关")
            return filtered
        else:
            print("[AI 筛选] AI 返回格式错误，使用关键词筛选结果")
            return news_list

    except Exception as e:
        print(f"[AI 筛选] 失败: {e}，使用关键词筛选结果")
        return news_list


# ═══════════════════════════════════════════════════════════════
# 存储到数据库
# ═══════════════════════════════════════════════════════════════

def save_to_db(news_list: List[Dict]) -> int:
    """将新闻存入数据库"""
    saved = 0
    today = datetime.now().strftime("%Y-%m-%d")

    # 清空旧数据
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM news")
    conn.commit()
    conn.close()

    for item in news_list:
        record = {
            "title": item.get("title", ""),
            "excerpt": item.get("summary", item.get("title", ""))[:100],
            "content": item.get("summary"),
            "category": "行业动态",
            "source": item.get("source", ""),
            "source_url": item.get("url", ""),
            "tags": json.dumps([], ensure_ascii=False),
            "published_at": item.get("published_at", today),
        }

        if insert_news(record):
            saved += 1

    print(f"[数据库] 保存 {saved} 条新闻")
    return saved


def get_connection():
    """获取数据库连接"""
    db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "downinfo.db")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


# ═══════════════════════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════════════════════

def collect_news(use_ai_filter: bool = True) -> List[Dict]:
    """
    采集新闻主流程

    铁律：所有数据必须来自 TrendRadar

    Args:
        use_ai_filter: 是否使用 AI 精确筛选（推荐）

    Returns:
        新闻列表
    """
    print("=" * 60)
    print(f"羽绒行业新闻采集 v3.0 - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("数据源：TrendRadar（热榜 + RSS）")
    print("=" * 60)

    all_news = []

    # 1. 从 TrendRadar 读取热榜数据
    print("\n[1. TrendRadar 热榜数据]")
    hot_news = read_trendradar_news_db()
    all_news.extend(hot_news)

    # 2. 从 TrendRadar 读取 RSS 数据
    print("\n[2. TrendRadar RSS 数据]")
    rss_news = read_trendradar_rss_db()
    all_news.extend(rss_news)

    # 3. 从 TrendRadar 行业爬虫获取行业新闻
    print("\n[3. TrendRadar 行业爬虫]")
    industry_news = fetch_trendradar_industry_news()
    all_news.extend(industry_news)

    print(f"\n[汇总] 共 {len(all_news)} 条原始数据")

    # 3. 去重
    seen_titles = set()
    unique_news = []
    for item in all_news:
        title = item.get("title", "")
        if title and title not in seen_titles:
            seen_titles.add(title)
            unique_news.append(item)

    print(f"[去重] 去重后 {len(unique_news)} 条")

    # 4. 关键词预筛选
    print("\n[3. 关键词预筛选]")
    pre_filtered = filter_with_keywords(unique_news)

    # 5. AI 精确筛选
    if use_ai_filter and pre_filtered:
        print("\n[4. AI 精确筛选]")
        final_news = filter_with_ai(pre_filtered)
    else:
        final_news = pre_filtered

    # 6. 设置默认分类
    for item in final_news:
        item["category"] = "行业动态"
        item["excerpt"] = item.get("summary", item.get("title", ""))[:80]
        item["tags"] = []

    # 7. 存入数据库
    print("\n[5. 存入数据库]")
    save_to_db(final_news)

    print("=" * 60)
    print(f"采集完成，共 {len(final_news)} 条羽绒行业相关新闻")
    print("=" * 60)

    return final_news


# ═══════════════════════════════════════════════════════════════
# 命令行入口
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="羽绒行业新闻采集器 v3.0")
    parser.add_argument("command", choices=["collect"], help="命令")
    parser.add_argument("--no-ai", action="store_true", help="禁用 AI 筛选")

    args = parser.parse_args()

    if args.command == "collect":
        collect_news(use_ai_filter=not args.no_ai)
