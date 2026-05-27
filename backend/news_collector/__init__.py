"""
羽绒行业新闻采集器 v4.0
集成 DownInfoCollector 数据库（替代 TrendRadar）

数据流：
1. DownInfoCollector SQLite DB → 相关性筛选 (>=0.3)
2. 支持多平台数据：微博、知乎、头条、B站、抖音、行业网站
3. 向后兼容 TrendRadar（可选）

铁律：优先使用 DownInfoCollector 数据，按相关性分数筛选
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

# DownInfoCollector 数据库路径
COLLECTOR_DB_PATH = "/Users/huang/Documents/MyProject/DownInfoAssistant/DownInfoCollector/data/collector.db"

# 默认最低相关性分数
DEFAULT_MIN_RELEVANCE = 0.3

# TrendRadar 路径（向后兼容，可选）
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

# 过滤词
FILTER_WORDS = [
    "震惊", "必看", "热搜", "网红", "直播带货",
    "八卦", "绯闻", "恋情", "分手", "结婚",
]

# 平台名称映射
PLATFORM_NAMES = {
    "weibo": "微博",
    "zhihu": "知乎",
    "toutiao": "今日头条",
    "bilibili": "B站",
    "douyin": "抖音",
    "industry_site": "行业网站",
    "rss": "RSS订阅",
    "hotlist": "热榜",
}


# ═══════════════════════════════════════════════════════════════
# DownInfoCollector 数据库读取
# ═══════════════════════════════════════════════════════════════

def is_collector_available() -> bool:
    """检查 DownInfoCollector 数据库是否可用"""
    return os.path.exists(COLLECTOR_DB_PATH)


def read_collector_articles(
    min_relevance: float = DEFAULT_MIN_RELEVANCE,
    platform: str = None,
    limit: int = 500,
) -> List[Dict]:
    """
    从 DownInfoCollector 数据库读取文章

    Args:
        min_relevance: 最低相关性分数 (0-1)
        platform: 平台过滤 (weibo, zhihu, toutiao, bilibili, douyin, industry_site)
        limit: 最大数量

    Returns:
        文章列表
    """
    if not is_collector_available():
        print(f"[DownInfoCollector] 数据库不存在: {COLLECTOR_DB_PATH}")
        return []

    articles = []
    try:
        conn = sqlite3.connect(COLLECTOR_DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        sql = "SELECT * FROM articles WHERE relevance_score >= ?"
        params = [min_relevance]

        if platform:
            sql += " AND platform = ?"
            params.append(platform)

        sql += " ORDER BY published_at DESC LIMIT ?"
        params.append(limit)

        cursor.execute(sql, params)

        for row in cursor.fetchall():
            # 解析 JSON 字段
            categories = json.loads(row["categories"]) if row["categories"] else []
            keywords = json.loads(row["keywords"]) if row["keywords"] else []

            # 发布时间格式化
            published_at = row["published_at"]
            if published_at and "T" in published_at:
                published_at = published_at.split("T")[0]
            elif not published_at:
                published_at = datetime.now().strftime("%Y-%m-%d")

            # 平台名称
            platform_name = PLATFORM_NAMES.get(row["platform"], row["platform"])

            articles.append({
                "id": row["id"],
                "title": row["title"] or "",
                "content": row["content"] or "",
                "summary": row["summary"] or "",
                "excerpt": (row["summary"] or row["content"] or "")[:100],
                "source": platform_name,
                "platform": row["platform"],
                "source_url": row["source_url"] or "",
                "url": row["source_url"] or "",
                "published_at": published_at,
                "category": categories[0] if categories else "行业动态",
                "tags": keywords,
                "keywords": keywords,
                "relevance_score": row["relevance_score"] or 0.0,
                "author_name": row["author_name"] or "",
                "content_type": row["content_type"] or "article",
                "data_type": "collector",
            })

        conn.close()
        print(f"[DownInfoCollector] 读取 {len(articles)} 条文章 (relevance >= {min_relevance})")

    except Exception as e:
        print(f"[DownInfoCollector] 读取失败: {e}")

    return articles


def get_collector_stats() -> Dict:
    """获取 DownInfoCollector 统计信息"""
    if not is_collector_available():
        return {"available": False, "total": 0}

    try:
        conn = sqlite3.connect(COLLECTOR_DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # 总数
        cursor.execute("SELECT COUNT(*) as count FROM articles")
        total = cursor.fetchone()["count"]

        # 按平台统计
        cursor.execute("SELECT platform, COUNT(*) as count FROM articles GROUP BY platform")
        by_platform = {row["platform"]: row["count"] for row in cursor.fetchall()}

        # 高相关性数量
        cursor.execute("SELECT COUNT(*) as count FROM articles WHERE relevance_score >= 0.3")
        high_relevance = cursor.fetchone()["count"]

        # 平均相关性
        cursor.execute("SELECT AVG(relevance_score) as avg FROM articles WHERE relevance_score > 0")
        avg_relevance = cursor.fetchone()["avg"] or 0.0

        conn.close()

        return {
            "available": True,
            "path": COLLECTOR_DB_PATH,
            "total": total,
            "high_relevance": high_relevance,
            "avg_relevance": round(avg_relevance, 3),
            "by_platform": by_platform,
        }

    except Exception as e:
        print(f"[DownInfoCollector] 统计失败: {e}")
        return {"available": False, "total": 0, "error": str(e)}


# ═══════════════════════════════════════════════════════════════
# TrendRadar 数据读取（向后兼容）
# ═══════════════════════════════════════════════════════════════

def read_trendradar_news_db(date: str = None) -> List[Dict]:
    """
    从 TrendRadar 数据库读取热榜新闻（向后兼容）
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
    从 TrendRadar 数据库读取 RSS 新闻（向后兼容）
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


# ═══════════════════════════════════════════════════════════════
# AI 筛选（可选）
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

        # 关键词匹配
        for keyword in DOWN_KEYWORDS:
            if keyword in title:
                item["matched_keyword"] = keyword
                matched.append(item)
                break

    print(f"[关键词预筛选] {len(matched)}/{len(news_list)} 条可能相关")
    return matched


def filter_with_ai(news_list: List[Dict]) -> List[Dict]:
    """
    AI 精确筛选羽绒行业相关新闻
    """
    if not news_list:
        return []

    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from ai_service import call_ai_json, is_configured

        if not is_configured():
            print("[AI 筛选] AI 未配置，使用关键词筛选结果")
            return news_list

        titles = [{"index": i, "title": item["title"]} for i, item in enumerate(news_list)]

        prompt = f"""你是羽绒行业专家。请从以下新闻标题中筛选出与羽绒行业**直接相关**的新闻。

筛选标准：
1. 直接涉及羽绒、鹅绒、鸭绒、羽毛原料
2. 涉及羽绒服、羽绒被等羽绒制品
3. 涉及羽绒行业标准、检测、认证
4. 涉及羽绒行业企业（波司登、鸭鸭、柳桥等）
5. 涉及羽绒价格、市场、贸易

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
            return news_list

    except Exception as e:
        print(f"[AI 筛选] 失败: {e}")
        return news_list


# ═══════════════════════════════════════════════════════════════
# 存储到本地数据库
# ═══════════════════════════════════════════════════════════════

def save_to_db(news_list: List[Dict]) -> int:
    """将新闻存入本地数据库"""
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
            "excerpt": item.get("summary", item.get("excerpt", item.get("title", "")))[:100],
            "content": item.get("content") or item.get("summary"),
            "category": item.get("category", "行业动态"),
            "source": item.get("source", ""),
            "source_url": item.get("url") or item.get("source_url", ""),
            "tags": json.dumps(item.get("tags", []), ensure_ascii=False),
            "published_at": item.get("published_at", today),
        }

        if insert_news(record):
            saved += 1

    print(f"[数据库] 保存 {saved} 条新闻")
    return saved


def get_connection():
    """获取本地数据库连接"""
    db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "downinfo.db")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


# ═══════════════════════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════════════════════

def collect_news(
    use_collector: bool = True,
    use_trendradar_db: bool = False,
    use_ai_filter: bool = False,
    min_relevance: float = DEFAULT_MIN_RELEVANCE,
) -> List[Dict]:
    """
    采集新闻主流程

    Args:
        use_collector: 使用 DownInfoCollector 数据库（推荐）
        use_trendradar_db: 使用 TrendRadar 数据库（向后兼容）
        use_ai_filter: 是否使用 AI 精确筛选
        min_relevance: 最低相关性分数 (0-1)

    Returns:
        新闻列表
    """
    print("=" * 60)
    print(f"羽绒行业新闻采集 v4.0 - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 60)

    all_news = []

    # 1. 优先从 DownInfoCollector 读取
    if use_collector and is_collector_available():
        print("\n[1. DownInfoCollector 数据库]")
        stats = get_collector_stats()
        print(f"   数据库: {stats.get('path', 'N/A')}")
        print(f"   总文章: {stats.get('total', 0)}")
        print(f"   高相关性(>=0.3): {stats.get('high_relevance', 0)}")

        collector_news = read_collector_articles(min_relevance=min_relevance)
        all_news.extend(collector_news)
        print(f"   ✓ 读取 {len(collector_news)} 条文章")

    # 2. 从 TrendRadar 读取（向后兼容）
    if use_trendradar_db or not is_collector_available():
        print("\n[2. TrendRadar 热榜数据]")
        hot_news = read_trendradar_news_db()
        all_news.extend(hot_news)

        print("\n[3. TrendRadar RSS 数据]")
        rss_news = read_trendradar_rss_db()
        all_news.extend(rss_news)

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

    # 4. 关键词预筛选（仅对非 collector 数据）
    non_collector_news = [n for n in unique_news if n.get("data_type") != "collector"]
    if non_collector_news:
        print("\n[4. 关键词预筛选 (TrendRadar 数据)]")
        pre_filtered = filter_with_keywords(non_collector_news)
    else:
        pre_filtered = []

    # collector 数据已按相关性筛选，直接使用
    collector_news = [n for n in unique_news if n.get("data_type") == "collector"]

    # 5. AI 精确筛选（可选）
    if use_ai_filter and pre_filtered:
        print("\n[5. AI 精确筛选]")
        ai_filtered = filter_with_ai(pre_filtered)
    else:
        ai_filtered = pre_filtered

    # 合并结果
    final_news = collector_news + ai_filtered

    # 6. 设置默认分类
    for item in final_news:
        if not item.get("category"):
            item["category"] = "行业动态"
        if not item.get("excerpt"):
            item["excerpt"] = (item.get("summary") or item.get("title", ""))[:80]
        if not item.get("tags"):
            item["tags"] = item.get("keywords", [])

    # 7. 存入本地数据库（可选）
    print("\n[6. 存入本地数据库]")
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

    parser = argparse.ArgumentParser(description="羽绒行业新闻采集器 v4.0")
    parser.add_argument("command", choices=["collect", "stats"], help="命令")
    parser.add_argument("--no-ai", action="store_true", help="禁用 AI 筛选")
    parser.add_argument("--trendradar", action="store_true", help="使用 TrendRadar 数据源")
    parser.add_argument("--min-relevance", type=float, default=0.3, help="最低相关性分数")

    args = parser.parse_args()

    if args.command == "collect":
        collect_news(
            use_collector=not args.trendradar,
            use_trendradar_db=args.trendradar,
            use_ai_filter=not args.no_ai,
            min_relevance=args.min_relevance,
        )
    elif args.command == "stats":
        stats = get_collector_stats()
        if stats.get("available"):
            print(f"DownInfoCollector 统计:")
            print(f"  总文章数: {stats['total']}")
            print(f"  高相关性(>=0.3): {stats['high_relevance']}")
            print(f"  平均相关性: {stats['avg_relevance']}")
            print(f"\n按平台分布:")
            for platform, count in stats.get("by_platform", {}).items():
                name = PLATFORM_NAMES.get(platform, platform)
                print(f"  {name}: {count}")
        else:
            print("DownInfoCollector 数据库不可用")
