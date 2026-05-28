"""
DownInfoCollector 数据库读取模块

从 DownInfoCollector 的 SQLite 数据库读取行业新闻数据。
替代原有的 TrendRadar 数据源。

数据库路径: ../../DownInfoCollector/data/collector.db
表结构: articles (id, platform, source_id, source_url, title, content, ...)

特性：
- 支持按相关性分数筛选
- 对未评分文章自动计算关键词相关性
- 完全兼容前端 API 格式
"""

import sqlite3
import os
import json
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any
from contextlib import contextmanager
from pathlib import Path

# ═══════════════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════════════

# DownInfoCollector 数据库路径（默认使用本仓库内置 Collector，可用环境变量覆盖）
_COLLECTOR_DB_PATH = os.getenv(
    "DOWNINFO_COLLECTOR_DB",
    str(Path(__file__).parent.parent / "DownInfoCollector" / "data" / "collector.db"),
)

# 默认最低相关性分数
DEFAULT_MIN_RELEVANCE = 0.3

# 平台名称映射
PLATFORM_NAMES = {
    "weibo": "微博",
    "wechat": "微信公众号",
    "zhihu": "知乎",
    "toutiao": "今日头条",
    "bilibili": "B站",
    "douyin": "抖音",
    "industry_site": "行业网站",
    "rss": "RSS订阅",
    "hotlist": "热榜",
}

# 内容类型映射
CONTENT_TYPE_NAMES = {
    "article": "文章",
    "post": "帖子",
    "video": "视频",
    "comment": "评论",
}

# ═══════════════════════════════════════════════════════════════
# 关键词相关性计算
# ═══════════════════════════════════════════════════════════════
# 当文章没有 relevance_score 时，使用关键词匹配计算基础相关性

# 核心关键词（匹配到任一即高相关）
CORE_KEYWORDS = [
    "羽绒", "鹅绒", "鸭绒", "绒子", "蓬松度",
    "羽绒服", "羽绒被", "羽绒枕",
    "白鸭绒", "灰鸭绒", "白鹅绒", "灰鹅绒",
    "RDS", "GB/T 14272", "绒子含量", "含绒量",
    "波司登", "鸭鸭", "雪中飞", "千仞岗", "艾莱依", "柳桥", "华英", "古麒",
]

# 行业相关关键词（匹配到即中等相关）
INDUSTRY_KEYWORDS = [
    "纺织", "服装", "保暖", "填充", "家纺",
    "面料", "棉花", "纤维", "织造",
    "出口", "进口", "贸易", "供应链",
    "制造业", "工业", "生产",
    "冬天", "御寒",
    "电商", "零售", "消费",
]

# 负面过滤词（包含则降低相关性）
FILTER_WORDS = [
    "震惊", "必看", "热搜", "网红", "直播带货",
    "八卦", "绯闻", "恋情", "分手", "结婚",
    "搞笑", "段子", "整蛊", "恶搞",
]


def compute_keyword_relevance(title: str, content: str = "") -> float:
    """
    基于关键词匹配计算文章相关性分数

    评分规则：
    - 核心关键词匹配: +0.3 每个（上限 0.7）
    - 行业关键词匹配: +0.1 每个（上限 0.3）
    - 过滤词匹配: -0.2 每个
    - 最终分数限制在 0.0 ~ 1.0

    Args:
        title: 文章标题
        content: 文章内容

    Returns:
        相关性分数 (0.0 ~ 1.0)
    """
    if not title:
        return 0.0

    text = (title + " " + content).lower()
    score = 0.0

    # 核心关键词匹配
    core_hits = sum(1 for kw in CORE_KEYWORDS if kw in text)
    score += min(core_hits * 0.3, 0.7)

    # 行业关键词匹配
    industry_hits = sum(1 for kw in INDUSTRY_KEYWORDS if kw in text)
    score += min(industry_hits * 0.1, 0.3)

    # 过滤词惩罚
    filter_hits = sum(1 for fw in FILTER_WORDS if fw in text)
    score -= filter_hits * 0.2

    # 限制范围
    return max(0.0, min(1.0, score))


# ═══════════════════════════════════════════════════════════════
# 数据库连接
# ═══════════════════════════════════════════════════════════════

def get_collector_db_path() -> str:
    """获取 DownInfoCollector 数据库路径"""
    return _COLLECTOR_DB_PATH


def is_collector_db_available() -> bool:
    """检查 DownInfoCollector 数据库是否可用"""
    return os.path.exists(_COLLECTOR_DB_PATH)


@contextmanager
def get_collector_connection():
    """获取 DownInfoCollector 数据库连接"""
    if not is_collector_db_available():
        raise FileNotFoundError(f"DownInfoCollector 数据库不存在: {_COLLECTOR_DB_PATH}")

    conn = sqlite3.connect(_COLLECTOR_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


# ═══════════════════════════════════════════════════════════════
# 文章查询
# ═══════════════════════════════════════════════════════════════

# 价格/行情相关关键词（这些内容在数据板块展示，不在信息板块）
PRICE_KEYWORDS = ['价格', '行情', '报价', '日报', '周报', '月报', '价格行情']

# 默认时效性：最近N天
DEFAULT_RECENCY_DAYS = 7


def get_articles(
    limit: int = 20,
    offset: int = 0,
    platform: Optional[str] = None,
    min_relevance: float = DEFAULT_MIN_RELEVANCE,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    category: Optional[str] = None,
    exclude_price: bool = True,
    recency_days: int = DEFAULT_RECENCY_DAYS,
) -> List[Dict[str, Any]]:
    """
    查询文章列表

    对于已设置 relevance_score 的文章，直接使用存储的分数。
    对于未评分的文章（relevance_score = 0 或 NULL），自动使用关键词计算相关性。

    Args:
        limit: 返回数量限制
        offset: 偏移量（分页）
        platform: 平台过滤 (weibo, zhihu, toutiao, bilibili, douyin, industry_site)
        min_relevance: 最低相关性分数 (0-1)，默认 0.3
        start_date: 开始日期 (YYYY-MM-DD)
        end_date: 结束日期 (YYYY-MM-DD)
        category: 分类过滤
        exclude_price: 是否排除价格/行情内容（默认True，这些在数据板块展示）
        recency_days: 时效性限制，只返回最近N天的新闻（默认3天）

    Returns:
        文章列表（字典格式，兼容前端 API）
    """
    if not is_collector_db_available():
        return []

    # 第一步：获取所有候选文章
    with get_collector_connection() as conn:
        cursor = conn.cursor()

        sql = "SELECT * FROM articles WHERE 1=1"
        params = []

        # 平台过滤
        if platform:
            sql += " AND platform = ?"
            params.append(platform)

        # 日期范围
        if start_date:
            sql += " AND published_at >= ?"
            params.append(start_date)
        elif recency_days > 0:
            # 默认时效性：最近N天
            sql += " AND published_at >= date('now', ?)"
            params.append(f'-{recency_days} days')

        if end_date:
            sql += " AND published_at <= ?"
            params.append(end_date)

        # 排序：先按相关性，再按时间
        sql += " ORDER BY relevance_score DESC, published_at DESC LIMIT ?"
        fetch_limit = max(limit * 20, 1000) if min_relevance > 0 else limit * 5
        params.append(fetch_limit)

        cursor.execute(sql, params)
        rows = cursor.fetchall()

    # 第二步：转换、过滤、去重
    articles = []
    seen_titles = set()  # 用于去重

    for row in rows:
        article = _row_to_article(row)
        title = article.get("title", "")

        # 去重：相同标题只保留一条
        if title in seen_titles:
            continue

        # 过滤微博用户主页噪音（"xxx的微博_微博" 格式）
        if article.get("platform") == "weibo" and title.endswith("_微博"):
            continue

        # 排除价格/行情相关内容（仅对非微信平台，微信公众号内容即使含价格词也是新闻）
        if exclude_price and article.get("platform") != "wechat":
            if any(kw in title for kw in PRICE_KEYWORDS):
                continue
            cats = article.get("_raw", {}).get("categories", [])
            if "price" in cats or "market" in cats:
                continue

        # 如果文章没有相关性分数，计算关键词相关性
        if article["relevanceScore"] == 0.0 or article.get("_computed_relevance") is True:
            computed = compute_keyword_relevance(
                article["title"],
                article.get("content", "")[:500]
            )
            article["relevanceScore"] = round(computed, 2)
            article["_computed_relevance"] = True

        # 应用相关性过滤
        if article["relevanceScore"] >= min_relevance:
            seen_titles.add(title)
            articles.append(article)

    # 第三步：排序（按相关性降序，同分按时间降序）
    def _sort_key(a):
        pub = a.get("publishedAt", "")
        pub_int = int(pub.replace("-", "")) if pub and len(pub) >= 10 else 0
        return (-a["relevanceScore"], -pub_int)

    articles.sort(key=_sort_key)

    # 第四步：分页
    return articles[offset:offset + limit]


def get_article_by_id(article_id: str) -> Optional[Dict[str, Any]]:
    """获取单篇文章详情"""
    if not is_collector_db_available():
        return None

    with get_collector_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM articles WHERE id = ?", (article_id,))
        row = cursor.fetchone()

        if not row:
            return None

        article = _row_to_article(row)

        # 如果没有相关性分数，计算
        if article["relevanceScore"] == 0.0:
            computed = compute_keyword_relevance(
                article["title"],
                article.get("content", "")[:500]
            )
            article["relevanceScore"] = round(computed, 2)

        return article


def search_articles(
    query: str,
    limit: int = 20,
    min_relevance: float = 0.0,
) -> List[Dict[str, Any]]:
    """
    搜索文章（标题或内容匹配）

    Args:
        query: 搜索关键词
        limit: 返回数量
        min_relevance: 最低相关性分数

    Returns:
        匹配的文章列表
    """
    if not is_collector_db_available():
        return []

    with get_collector_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM articles
            WHERE title LIKE ? OR content LIKE ?
            ORDER BY published_at DESC
            LIMIT ?
        """, (f"%{query}%", f"%{query}%", limit * 3))
        rows = cursor.fetchall()

    # 转换并计算相关性
    articles = []
    for row in rows:
        article = _row_to_article(row)

        if article["relevanceScore"] == 0.0:
            computed = compute_keyword_relevance(
                article["title"],
                article.get("content", "")[:500]
            )
            article["relevanceScore"] = round(computed, 2)
            article["_computed_relevance"] = True

        if article["relevanceScore"] >= min_relevance:
            articles.append(article)

    # 按相关性排序
    articles.sort(key=lambda a: a["relevanceScore"], reverse=True)

    return articles[:limit]


def get_articles_by_platform(
    platform: str,
    limit: int = 20,
    min_relevance: float = DEFAULT_MIN_RELEVANCE,
) -> List[Dict[str, Any]]:
    """获取指定平台的文章"""
    return get_articles(
        limit=limit,
        platform=platform,
        min_relevance=min_relevance,
    )


# ═══════════════════════════════════════════════════════════════
# 统计信息
# ═══════════════════════════════════════════════════════════════

def get_collector_stats() -> Dict[str, Any]:
    """
    获取 DownInfoCollector 统计信息

    Returns:
        统计数据字典
    """
    if not is_collector_db_available():
        return {
            "available": False,
            "path": _COLLECTOR_DB_PATH,
            "total_articles": 0,
            "by_platform": {},
            "recent_24h": 0,
            "avg_relevance": 0.0,
        }

    with get_collector_connection() as conn:
        cursor = conn.cursor()

        # 总文章数
        cursor.execute("SELECT COUNT(*) as count FROM articles")
        total = cursor.fetchone()["count"]

        # 按平台统计
        cursor.execute("""
            SELECT platform, COUNT(*) as count
            FROM articles
            GROUP BY platform
        """)
        by_platform = {row["platform"]: row["count"] for row in cursor.fetchall()}

        # 最近24小时
        cursor.execute("""
            SELECT COUNT(*) as count FROM articles
            WHERE crawled_at >= datetime('now', '-24 hours')
        """)
        recent_24h = cursor.fetchone()["count"]

        # 平均相关性（仅考虑有分数的）
        cursor.execute("""
            SELECT AVG(relevance_score) as avg
            FROM articles
            WHERE relevance_score > 0
        """)
        avg_relevance = cursor.fetchone()["avg"] or 0.0

        # 高相关性文章数（>= 0.3，已评分）
        cursor.execute("""
            SELECT COUNT(*) as count FROM articles
            WHERE relevance_score >= 0.3
        """)
        high_relevance_scored = cursor.fetchone()["count"]

        # 未评分文章数
        cursor.execute("""
            SELECT COUNT(*) as count FROM articles
            WHERE relevance_score IS NULL OR relevance_score = 0
        """)
        unscored = cursor.fetchone()["count"]

        return {
            "available": True,
            "path": _COLLECTOR_DB_PATH,
            "total_articles": total,
            "by_platform": by_platform,
            "recent_24h": recent_24h,
            "avg_relevance": round(avg_relevance, 3),
            "high_relevance_count": high_relevance_scored,
            "unscored_count": unscored,
        }


def count_articles(
    platform: Optional[str] = None,
    min_relevance: float = DEFAULT_MIN_RELEVANCE,
) -> int:
    """
    统计满足条件的文章数量

    注意：由于需要对未评分文章计算关键词相关性，
    此函数会扫描所有候选文章，性能略低于纯 SQL 计数。
    对于精确的已评分文章计数，使用 get_collector_stats()。
    """
    if not is_collector_db_available():
        return 0

    # 快速路径：如果不需要相关性过滤，直接 SQL 计数
    if min_relevance <= 0:
        with get_collector_connection() as conn:
            cursor = conn.cursor()
            sql = "SELECT COUNT(*) as count FROM articles WHERE 1=1"
            params = []
            if platform:
                sql += " AND platform = ?"
                params.append(platform)
            cursor.execute(sql, params)
            return cursor.fetchone()["count"]

    # 需要相关性过滤：需要计算关键词相关性
    # 优化：已评分的文章可以用 SQL 过滤
    with get_collector_connection() as conn:
        cursor = conn.cursor()

        # 已评分且满足条件的
        sql = "SELECT COUNT(*) as count FROM articles WHERE relevance_score >= ?"
        params = [min_relevance]
        if platform:
            sql += " AND platform = ?"
            params.append(platform)
        cursor.execute(sql, params)
        scored_count = cursor.fetchone()["count"]

        # 未评分的需要关键词计算
        sql2 = "SELECT title, content FROM articles WHERE (relevance_score IS NULL OR relevance_score = 0)"
        params2 = []
        if platform:
            sql2 += " AND platform = ?"
            params2.append(platform)
        cursor.execute(sql2, params2)
        unscored_rows = cursor.fetchall()

    # 对未评分文章计算关键词相关性
    unscored_match = 0
    for row in unscored_rows:
        score = compute_keyword_relevance(row["title"], (row["content"] or "")[:500])
        if score >= min_relevance:
            unscored_match += 1

    return scored_count + unscored_match


# ═══════════════════════════════════════════════════════════════
# 数据转换（兼容前端 API 格式）
# ═══════════════════════════════════════════════════════════════

def _row_to_article(row: sqlite3.Row) -> Dict[str, Any]:
    """
    将数据库行转换为前端 API 兼容的文章字典

    字段映射:
    - id -> id
    - title -> title
    - content -> content
    - summary -> summary (用于 excerpt)
    - platform -> source (使用中文映射)
    - source_url -> url
    - published_at -> publishedAt
    - relevance_score -> relevanceScore
    - categories -> category (取第一个)
    - keywords -> tags
    - images -> images
    - videos -> videos
    """
    # 解析 JSON 字段
    images = json.loads(row["images"]) if row["images"] else []
    videos = json.loads(row["videos"]) if row["videos"] else []
    categories = json.loads(row["categories"]) if row["categories"] else []
    keywords = json.loads(row["keywords"]) if row["keywords"] else []

    # 平台名称
    platform = row["platform"]
    source_name = PLATFORM_NAMES.get(platform, platform)

    # 发布时间格式化
    published_at = row["published_at"]
    if published_at:
        # 确保是 YYYY-MM-DD 格式
        if "T" in published_at:
            published_at = published_at.split("T")[0]
    else:
        published_at = datetime.now().strftime("%Y-%m-%d")

    # 相关性分数
    relevance_score = row["relevance_score"] or 0.0
    # 标记是否需要计算
    needs_computation = relevance_score == 0.0

    return {
        # 前端 API 标准字段
        "id": row["id"],
        "title": row["title"] or "",
        "summary": row["summary"] or _generate_excerpt(row["content"]),
        "content": row["content"] or "",
        "source": source_name,
        "platform": platform,
        "url": row["source_url"] or "",
        "publishedAt": published_at,
        "category": categories[0] if categories else "行业动态",
        "tags": keywords,
        "relevanceScore": relevance_score,

        # 扩展字段
        "images": images,
        "videos": videos,
        "authorName": row["author_name"] or "",
        "contentType": row["content_type"] or "article",

        # 内部标记：是否需要计算关键词相关性
        "_computed_relevance": needs_computation,

        # 原始字段（用于调试）
        "_raw": {
            "source_id": row["source_id"],
            "crawled_at": row["crawled_at"],
            "categories": categories,
        }
    }


def _generate_excerpt(content: Optional[str], max_length: int = 100) -> str:
    """从内容生成摘要"""
    if not content:
        return ""

    # 移除多余空白
    text = " ".join(content.split())

    # 截断
    if len(text) <= max_length:
        return text
    return text[:max_length] + "..."


# ═══════════════════════════════════════════════════════════════
# 同步到本地数据库（可选）
# ═══════════════════════════════════════════════════════════════

def sync_to_local_db(
    min_relevance: float = DEFAULT_MIN_RELEVANCE,
    days: int = 7,
) -> int:
    """
    将 DownInfoCollector 数据同步到本地 news 表

    用于保持向后兼容，让旧的 API 也能访问新数据。

    Args:
        min_relevance: 最低相关性分数
        days: 同步最近 N 天的数据

    Returns:
        同步的文章数量
    """
    from database import insert_news_batch

    # 计算日期范围
    start_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

    # 从 collector 读取
    articles = get_articles(
        limit=1000,
        min_relevance=min_relevance,
        start_date=start_date,
    )

    # 转换为本地格式
    news_list = []
    for article in articles:
        news_list.append({
            "title": article["title"],
            "excerpt": article["summary"],
            "content": article["content"],
            "category": article["category"],
            "source": article["source"],
            "source_url": article["url"],
            "tags": json.dumps(article["tags"], ensure_ascii=False),
            "published_at": article["publishedAt"],
        })

    # 批量插入
    return insert_news_batch(news_list)


# ═══════════════════════════════════════════════════════════════
# 批量更新相关性分数（维护工具）
# ═══════════════════════════════════════════════════════════════

def update_relevance_scores() -> int:
    """
    为所有未评分的文章计算并更新关键词相关性分数

    此函数会直接更新 DownInfoCollector 数据库中的 relevance_score 字段。

    Returns:
        更新的文章数量
    """
    if not is_collector_db_available():
        return 0

    updated = 0
    with get_collector_connection() as conn:
        cursor = conn.cursor()

        # 查找所有未评分的文章
        cursor.execute("""
            SELECT id, title, content
            FROM articles
            WHERE relevance_score IS NULL OR relevance_score = 0
        """)
        rows = cursor.fetchall()

        for row in rows:
            score = compute_keyword_relevance(
                row["title"],
                (row["content"] or "")[:500]
            )
            cursor.execute(
                "UPDATE articles SET relevance_score = ? WHERE id = ?",
                (round(score, 2), row["id"])
            )
            updated += 1

        conn.commit()

    return updated


# ═══════════════════════════════════════════════════════════════
# 命令行入口
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("DownInfoCollector 数据库读取测试")
    print("=" * 60)

    # 检查数据库
    if is_collector_db_available():
        print(f"✓ 数据库路径: {_COLLECTOR_DB_PATH}")

        # 统计
        stats = get_collector_stats()
        print(f"\n统计信息:")
        print(f"  总文章数: {stats['total_articles']}")
        print(f"  已评分且高相关性(>=0.3): {stats['high_relevance_count']}")
        print(f"  未评分: {stats.get('unscored_count', 'N/A')}")
        print(f"  平均相关性: {stats['avg_relevance']}")
        print(f"  最近24小时: {stats['recent_24h']}")

        print(f"\n按平台分布:")
        for platform, count in stats["by_platform"].items():
            name = PLATFORM_NAMES.get(platform, platform)
            print(f"  {name}: {count}")

        # 示例文章（含关键词相关性计算）
        print(f"\n最新文章 (min_relevance >= 0.3, 含关键词计算):")
        articles = get_articles(limit=10, min_relevance=0.3)
        for i, article in enumerate(articles, 1):
            computed = "(computed)" if article.get("_computed_relevance") else "(stored)"
            print(f"  {i}. [{article['source']}] {article['title'][:40]}...")
            print(f"     相关性: {article['relevanceScore']:.2f} {computed}")

        # 关键词相关性计算示例
        print(f"\n关键词相关性计算示例:")
        test_titles = [
            "波司登羽绒服2025秋冬新品发布",
            "今日股市大涨，三大指数飘红",
            "羽绒原料价格持续上涨，出口贸易增加",
            "明星八卦：某明星恋情曝光",
            "白鹅绒90%服装标最新报价",
        ]
        for title in test_titles:
            score = compute_keyword_relevance(title)
            print(f"  {title}: {score:.2f}")
    else:
        print(f"✗ 数据库不存在: {_COLLECTOR_DB_PATH}")
