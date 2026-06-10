"""
信息源发现模块

功能：
1. 从已知网站爬取外链，发现新的羽绒行业信息源
2. 评估信息源质量（内容数量、更新频率、相关性）
3. 存储到数据库，供后续采集使用

设计思路：
- 从种子网站（羽绒金网、中羽网等）爬取外链
- 通过关键词匹配识别羽绒行业相关网站
- 评估网站质量并打分
- 支持手动审核和自动启用
"""

import os
import re
import json
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Set
from urllib.parse import urljoin, urlparse
import time

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from database import get_connection

# ═══════════════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════════════

# 种子网站（已知的高质量信息源）
SEED_SOURCES = [
    # ─── 金绒网 RSS（高优先级）───
    {"name": "金绒网", "url": "https://www.golddown.cn/rss.xml", "category": "行业媒体", "source_type": "web", "authority": 92, "collect_method": "rss"},

    # ─── 价格行情源 ───
    {"name": "羽绒金网", "url": "http://www.yrjw.com", "category": "价格行情", "source_type": "web", "authority": 88, "collect_method": "html"},
    {"name": "中国羽绒信息网", "url": "https://www.cfd.com.cn/", "category": "行业协会", "source_type": "web", "authority": 95, "collect_method": "html"},
    {"name": "中国羽绒信息网-最新资讯", "url": "https://www.cfd.com.cn/index.php?s=%2FWeb%2FIndex%2Fthenew.html", "category": "行业协会", "source_type": "web", "authority": 96, "collect_method": "html"},
    {"name": "中国羽绒信息网-市场行情", "url": "https://www.cfd.com.cn/index.php?s=%2FWeb%2FIndex%2Ftagnews%2Ftag_id%2F10.html", "category": "价格行情", "source_type": "web", "authority": 96, "collect_method": "html"},
    {"name": "中国羽绒信息网-质量标准", "url": "https://www.cfd.com.cn/index.php?s=%2FWeb%2FStandard%2Fpreface.html", "category": "政策标准", "source_type": "web", "authority": 94, "collect_method": "html"},
    {"name": "唐贸羽绒城", "url": "http://www.downmall.com", "category": "价格行情", "source_type": "web", "authority": 86, "collect_method": "html"},
    {"name": "中国羽绒工业协会", "url": "http://www.cndown.org", "category": "行业协会", "source_type": "web", "authority": 95, "collect_method": "html"},
    {"name": "中国纺织报", "url": "https://www.ctn1986.com/", "category": "行业媒体", "source_type": "web", "authority": 86, "collect_method": "html"},
    {"name": "纺织中国在线-中国纺织报", "url": "https://www.ctn1986.com/index.php?c=content&a=list&catid=6", "category": "行业媒体", "source_type": "web", "authority": 84, "collect_method": "html"},
    {"name": "纺织服装周刊", "url": "https://www.taweekly.com/", "category": "行业媒体", "source_type": "web", "authority": 84, "collect_method": "html"},
    {"name": "中国服装协会", "url": "https://www.cnga.org.cn/", "category": "下游服装", "source_type": "web", "authority": 82, "collect_method": "html"},
    {"name": "中国家用纺织品行业协会", "url": "https://www.hometex.org.cn/", "category": "下游家纺", "source_type": "web", "authority": 80, "collect_method": "html"},
    {"name": "海关总署统计资讯", "url": "http://www.customs.gov.cn/customs/302249/302274/index.html", "category": "外贸海关", "source_type": "web", "authority": 90, "collect_method": "html"},
    {"name": "Bing新闻-羽绒行业", "url": "https://www.bing.com/news/search?q=%E7%BE%BD%E7%BB%92+%E8%A1%8C%E4%B8%9A&format=rss&setlang=zh-CN", "category": "新闻搜索", "source_type": "web", "authority": 74, "collect_method": "rss"},
    {"name": "Bing新闻-羽绒价格行情", "url": "https://www.bing.com/news/search?q=%E7%BE%BD%E7%BB%92+%E4%BB%B7%E6%A0%BC+%E8%A1%8C%E6%83%85&format=rss&setlang=zh-CN", "category": "新闻搜索", "source_type": "web", "authority": 76, "collect_method": "rss"},
    {"name": "Bing新闻-羽绒进出口", "url": "https://www.bing.com/news/search?q=%E7%BE%BD%E7%BB%92+%E8%BF%9B%E5%87%BA%E5%8F%A3&format=rss&setlang=zh-CN", "category": "新闻搜索", "source_type": "web", "authority": 76, "collect_method": "rss"},
    {"name": "Bing新闻-羽绒服供应链", "url": "https://www.bing.com/news/search?q=%E7%BE%BD%E7%BB%92%E6%9C%8D+%E4%BE%9B%E5%BA%94%E9%93%BE&format=rss&setlang=zh-CN", "category": "新闻搜索", "source_type": "web", "authority": 70, "collect_method": "rss"},
    {"name": "Bing新闻-鸭绒鹅绒", "url": "https://www.bing.com/news/search?q=%E9%B8%AD%E7%BB%92+%E9%B9%85%E7%BB%92&format=rss&setlang=zh-CN", "category": "新闻搜索", "source_type": "web", "authority": 74, "collect_method": "rss"},
]

WECHAT_SEED_SOURCES = [
    {"name": "中国羽绒工业协会", "url": "wechat://中国羽绒工业协会", "category": "微信公众号-协会", "source_type": "wechat", "authority": 96, "collect_method": "manual_url", "notes": "协会官方公众号，适合通过微信搜一搜/人工投稿URL/合规第三方接口接入。"},

    # ─── 高质量专业公众号（用户精选）───
    {"name": "曹宗华的羽绒生活", "url": "wechat://曹宗华的羽绒生活", "category": "微信公众号-专业知识", "source_type": "wechat", "authority": 88, "collect_method": "wechat_exporter", "notes": "曹宗华个人公众号，内容基础实用，贴近专业知识库，适合沉淀为知识条目。重点关注羽绒基础知识、选购指南、保养方法等。"},
    {"name": "绒知道", "url": "wechat://绒知道", "category": "微信公众号-原料分析", "source_type": "wechat", "authority": 90, "collect_method": "wechat_exporter", "notes": "月更深度分析号，内容专业，偏原料端分析。重点关注原料绒价格趋势、供需分析、产业链研究等。"},

    {"name": "中国纺织报", "url": "wechat://中国纺织报", "category": "微信公众号-媒体", "source_type": "wechat", "authority": 88, "collect_method": "manual_url", "notes": "权威纺织行业媒体公众号。"},
    {"name": "纺织服装周刊", "url": "wechat://纺织服装周刊", "category": "微信公众号-媒体", "source_type": "wechat", "authority": 86, "collect_method": "manual_url", "notes": "纺织服装行业综合媒体公众号。"},
    {"name": "中国服装协会", "url": "wechat://中国服装协会", "category": "微信公众号-协会", "source_type": "wechat", "authority": 84, "collect_method": "manual_url", "notes": "下游服装产业政策、品牌、会议动态。"},
    {"name": "中国家纺协会", "url": "wechat://中国家纺协会", "category": "微信公众号-协会", "source_type": "wechat", "authority": 82, "collect_method": "manual_url", "notes": "羽绒被、家纺消费与标准相关信息。"},
    {"name": "中国纺织工业联合会", "url": "wechat://中国纺织工业联合会", "category": "微信公众号-协会", "source_type": "wechat", "authority": 90, "collect_method": "manual_url", "notes": "宏观政策、产业趋势、会议活动。"},
    {"name": "中羽协", "url": "wechat://中羽协", "category": "微信公众号-协会", "source_type": "wechat", "authority": 96, "collect_method": "manual_url", "notes": "公开搜索中高相关公众号，重点关注协会通知、标准和出口数据。"},
    {"name": "金绒golddown", "url": "wechat://金绒golddown", "category": "微信公众号-检测标准", "source_type": "wechat", "authority": 84, "collect_method": "manual_url", "notes": "公开搜索中出现多篇新国标解读内容。"},
    {"name": "唐贸羽绒城", "url": "wechat://唐贸羽绒城", "category": "微信公众号-行情", "source_type": "wechat", "authority": 86, "collect_method": "manual_url", "notes": "行情和价格类公众号，适合补充市场端信号。"},
    {"name": "羽绒金网", "url": "wechat://羽绒金网", "category": "微信公众号-行情", "source_type": "wechat", "authority": 86, "collect_method": "manual_url", "notes": "行情和行业文章公众号，需通过公开搜索和文章 URL 持续验证质量。"},
    {"name": "羽绒金旺", "url": "wechat://羽绒金旺", "category": "微信公众号-行情", "source_type": "wechat", "authority": 86, "collect_method": "manual_url", "notes": "用户重点关注的高质量公众号源；需通过公开搜索、文章 URL 或合规第三方接口持续追踪。"},
    {"name": "为华检测", "url": "wechat://为华检测", "category": "微信公众号-检测标准", "source_type": "wechat", "authority": 80, "collect_method": "manual_url", "notes": "检测、标准、国标解读类内容来源。"},
    {"name": "服装供应链管理", "url": "wechat://服装供应链管理", "category": "微信公众号-供应链", "source_type": "wechat", "authority": 74, "collect_method": "manual_url", "notes": "下游服装供应链视角，作为行业需求端补充。"},
    {"name": "羽绒关务一点通", "url": "wechat://羽绒关务一点通", "category": "微信公众号-外贸海关", "source_type": "wechat", "authority": 86, "collect_method": "manual_url", "notes": "羽绒行业进出口关务专业公众号，重点跟踪羽绒外贸政策、关税动态、进出口数据。"},
]

# 行业关键词（用于识别相关性）
INDUSTRY_KEYWORDS = [
    "羽绒", "鸭绒", "鹅绒", "羽绒被", "羽绒服", "羽绒原料",
    "down", "feather", "duvet", " bedding",
    "纺织", "服装", "家纺", "填充",
    "采购", "行情", "价格", "批发",
]

# 排除的域名（避免采集无关网站）
EXCLUDED_DOMAINS = [
    "baidu.com", "google.com", "sogou.com", "so.com",
    "taobao.com", "jd.com", "tmall.com", "1688.com",
    "weibo.com", "weixin.qq.com", "qq.com",
    "facebook.com", "twitter.com", "instagram.com",
]


# ═══════════════════════════════════════════════════════════════
# 数据库操作
# ═══════════════════════════════════════════════════════════════

def init_source_table():
    """初始化信息源表"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS news_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                url TEXT UNIQUE NOT NULL,
                category TEXT DEFAULT '其他',
                quality_score REAL DEFAULT 0,
                relevance_score REAL DEFAULT 0,
                update_frequency REAL DEFAULT 0,
                content_count INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending',
                last_crawled TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                notes TEXT
            )
        """)
        _ensure_column(cursor, "news_sources", "source_type", "TEXT DEFAULT 'web'")
        _ensure_column(cursor, "news_sources", "authority", "REAL DEFAULT 0")
        _ensure_column(cursor, "news_sources", "collect_method", "TEXT DEFAULT 'html'")
        _ensure_column(cursor, "news_sources", "tags", "TEXT")
        _ensure_column(cursor, "news_sources", "failure_count", "INTEGER DEFAULT 0")
        _ensure_column(cursor, "news_sources", "success_count", "INTEGER DEFAULT 0")
        _ensure_column(cursor, "news_sources", "last_error", "TEXT")
        _ensure_column(cursor, "news_sources", "last_success_at", "TEXT")
        _ensure_column(cursor, "news_sources", "disabled_reason", "TEXT")

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS source_quality_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_name TEXT NOT NULL,
                source_url TEXT,
                source_type TEXT DEFAULT 'web',
                collect_method TEXT,
                fetched_count INTEGER DEFAULT 0,
                fresh_count INTEGER DEFAULT 0,
                candidate_count INTEGER DEFAULT 0,
                inserted_count INTEGER DEFAULT 0,
                avg_quality REAL DEFAULT 0,
                avg_relevance REAL DEFAULT 0,
                status TEXT DEFAULT 'ok',
                error TEXT,
                run_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_source_quality_logs_source ON source_quality_logs(source_name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_source_quality_logs_run_at ON source_quality_logs(run_at)")
        conn.commit()


def _ensure_column(cursor, table: str, column: str, definition: str):
    cursor.execute(f"PRAGMA table_info({table})")
    columns = {row[1] for row in cursor.fetchall()}
    if column not in columns:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def add_source(source: Dict) -> bool:
    """添加信息源"""
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR IGNORE INTO news_sources
                (name, url, category, source_type, authority, collect_method, quality_score,
                 relevance_score, status, created_at, notes, tags)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                source.get("name", ""),
                source.get("url", ""),
                source.get("category", "其他"),
                source.get("source_type", "web"),
                source.get("authority", source.get("quality_score", 0)),
                source.get("collect_method", "html"),
                source.get("quality_score", 0),
                source.get("relevance_score", 0),
                source.get("status", "pending"),
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                source.get("notes"),
                json.dumps(source.get("tags", []), ensure_ascii=False),
            ))
            conn.commit()
            return cursor.rowcount > 0
    except Exception as e:
        print(f"[信息源] 添加失败: {e}")
        return False


def update_source_score(source_id: int, quality: float, relevance: float, content_count: int):
    """更新信息源评分"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE news_sources
            SET quality_score = ?, relevance_score = ?, content_count = ?,
                last_crawled = ?, status = 'active'
            WHERE id = ?
        """, (
            quality, relevance, content_count,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            source_id,
        ))
        conn.commit()


def get_active_sources() -> List[Dict]:
    """获取所有启用的信息源"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM news_sources
            WHERE status = 'active'
            ORDER BY quality_score DESC
        """)
        return [dict(row) for row in cursor.fetchall()]


def get_active_collect_sources(source_type: Optional[str] = None, collect_method: Optional[str] = None) -> List[Dict]:
    """获取启用且可被采集器使用的信息源。"""
    clauses = ["status = 'active'"]
    params = []
    if source_type:
        clauses.append("source_type = ?")
        params.append(source_type)
    if collect_method:
        clauses.append("collect_method = ?")
        params.append(collect_method)

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"""
            SELECT * FROM news_sources
            WHERE {' AND '.join(clauses)}
            ORDER BY authority DESC, quality_score DESC, relevance_score DESC
        """, params)
        return [dict(row) for row in cursor.fetchall()]


def get_pending_sources() -> List[Dict]:
    """获取待审核的信息源"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM news_sources
            WHERE status = 'pending'
            ORDER BY relevance_score DESC
        """)
        return [dict(row) for row in cursor.fetchall()]


def get_all_sources() -> List[Dict]:
    """获取所有信息源，包括 paused/rejected。"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM news_sources
            ORDER BY
              CASE status WHEN 'active' THEN 0 WHEN 'pending' THEN 1 WHEN 'paused' THEN 2 ELSE 3 END,
              authority DESC, quality_score DESC, relevance_score DESC
        """)
        return [dict(row) for row in cursor.fetchall()]


def sync_source_metrics_from_news() -> int:
    """根据已入库新闻反写信源内容数、平均质量和最近抓取日期。"""
    init_source_table()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM news_sources")
        source_names = {row["name"] for row in cursor.fetchall()}
        cursor.execute("""
            SELECT source,
                   COUNT(*) AS content_count,
                   SUM(COALESCE(quality_score, 0)) AS quality_sum,
                   SUM(COALESCE(relevance_score, 0)) AS relevance_sum,
                   MAX(created_at) AS last_crawled
            FROM news
            WHERE source IS NOT NULL AND source != ''
            GROUP BY source
        """)
        rows = [dict(row) for row in cursor.fetchall()]

        metrics = {}
        for row in rows:
            raw_source = row["source"]
            target = raw_source if raw_source in source_names else None
            if not target and raw_source.startswith("微信公众号-"):
                stripped_source = raw_source.replace("微信公众号-", "", 1)
                if stripped_source in source_names:
                    target = stripped_source
            if not target and "中国羽绒信息网" in raw_source:
                target = "中国羽绒信息网"
            if not target:
                is_wechat = raw_source.startswith("微信公众号-")
                source_name = raw_source.replace("微信公众号-", "", 1) if is_wechat else raw_source
                source_url = f"wechat://{source_name}" if is_wechat else f"discovered://{raw_source}"
                cursor.execute("""
                    INSERT OR IGNORE INTO news_sources
                    (name, url, category, source_type, authority, collect_method, status, created_at, notes)
                    VALUES (?, ?, ?, ?, 60, ?, 'active', ?, '由已入库文章反向沉淀')
                """, (
                    raw_source,
                    source_url,
                    "微信公众号-反向发现" if is_wechat else "新闻反向发现",
                    "wechat" if is_wechat else "web",
                    "sogou_search" if is_wechat else "derived",
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ))
                target = raw_source
                source_names.add(raw_source)

            bucket = metrics.setdefault(target, {
                "count": 0,
                "quality_sum": 0,
                "relevance_sum": 0,
                "last_crawled": None,
            })
            bucket["count"] += row["content_count"] or 0
            bucket["quality_sum"] += row["quality_sum"] or 0
            bucket["relevance_sum"] += row["relevance_sum"] or 0
            if row["last_crawled"] and (
                not bucket["last_crawled"] or row["last_crawled"] > bucket["last_crawled"]
            ):
                bucket["last_crawled"] = row["last_crawled"]

        cursor.execute("UPDATE news_sources SET content_count = 0, last_crawled = NULL")
        updated = 0
        for name, metric in metrics.items():
            count = metric["count"] or 0
            avg_quality = round(metric["quality_sum"] / count, 1) if count else 0
            avg_relevance = round(metric["relevance_sum"] / count, 1) if count else 0
            cursor.execute("""
                UPDATE news_sources
                SET content_count = ?,
                    quality_score = CASE WHEN ? > 0 THEN ? ELSE quality_score END,
                    relevance_score = CASE WHEN ? > 0 THEN ? ELSE relevance_score END,
                    last_crawled = ?
                WHERE name = ?
            """, (
                count,
                avg_quality,
                avg_quality,
                avg_relevance,
                avg_relevance,
                metric["last_crawled"],
                name,
            ))
            updated += cursor.rowcount
        conn.commit()
        return updated


def record_source_quality_log(
    source_name: str,
    fetched_count: int = 0,
    fresh_count: int = 0,
    candidate_count: int = 0,
    inserted_count: int = 0,
    avg_quality: float = 0,
    avg_relevance: float = 0,
    status: str = "ok",
    error: Optional[str] = None,
) -> None:
    """记录单个信源在一次采集运行中的表现，用于后续自动维护。"""
    init_source_table()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT url, source_type, collect_method
            FROM news_sources
            WHERE name = ?
            LIMIT 1
        """, (source_name,))
        source = cursor.fetchone()
        cursor.execute("""
            INSERT INTO source_quality_logs
            (source_name, source_url, source_type, collect_method, fetched_count, fresh_count,
             candidate_count, inserted_count, avg_quality, avg_relevance, status, error, run_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            source_name,
            source["url"] if source else None,
            source["source_type"] if source else "web",
            source["collect_method"] if source else None,
            fetched_count,
            fresh_count,
            candidate_count,
            inserted_count,
            avg_quality,
            avg_relevance,
            status,
            error,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ))
        if status == "ok" and (fresh_count > 0 or inserted_count > 0):
            cursor.execute("""
                UPDATE news_sources
                SET success_count = COALESCE(success_count, 0) + 1,
                    failure_count = 0,
                    last_success_at = ?,
                    last_error = NULL
                WHERE name = ?
            """, (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), source_name))
        elif status in {"failed", "stale"}:
            cursor.execute("""
                UPDATE news_sources
                SET failure_count = COALESCE(failure_count, 0) + 1,
                    last_error = ?
                WHERE name = ?
            """, (error or status, source_name))
        conn.commit()


def maintain_source_health(stale_days: int = 14, failure_threshold: int = 5, min_quality: float = 45) -> Dict[str, int]:
    """根据信源表现自动降权/暂停，形成发现-采集-维护闭环。"""
    init_source_table()
    sync_source_metrics_from_news()
    now = datetime.now()
    stats = {"paused": 0, "reactivated": 0, "kept": 0}

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM news_sources")
        sources = [dict(row) for row in cursor.fetchall()]

        for source in sources:
            status = source.get("status")
            source_type = source.get("source_type") or "web"
            collect_method = source.get("collect_method") or "html"
            content_count = int(source.get("content_count") or 0)
            quality = float(source.get("quality_score") or 0)
            failures = int(source.get("failure_count") or 0)
            last_crawled = source.get("last_crawled")

            if source_type == "wechat" and collect_method == "manual_url" and content_count == 0:
                stats["kept"] += 1
                continue

            stale = False
            if last_crawled:
                try:
                    stale = now - datetime.strptime(last_crawled[:19], "%Y-%m-%d %H:%M:%S") > timedelta(days=stale_days)
                except ValueError:
                    stale = True
            elif content_count > 0:
                stale = True

            should_pause = (
                status == "active"
                and (
                    failures >= failure_threshold
                    or (content_count > 0 and quality < min_quality)
                    or stale
                )
            )

            if should_pause:
                reason = "连续采集失败" if failures >= failure_threshold else "低质量" if quality < min_quality else "长期无新内容"
                cursor.execute("""
                    UPDATE news_sources
                    SET status = 'paused',
                        disabled_reason = ?,
                        notes = COALESCE(notes, '')
                    WHERE id = ?
                """, (reason, source["id"]))
                stats["paused"] += cursor.rowcount
            elif status == "paused" and content_count > 0 and quality >= min_quality and not stale:
                cursor.execute("""
                    UPDATE news_sources
                    SET status = 'active',
                        disabled_reason = NULL
                    WHERE id = ?
                """, (source["id"],))
                stats["reactivated"] += cursor.rowcount
            else:
                stats["kept"] += 1

        conn.commit()

    return stats


# ═══════════════════════════════════════════════════════════════
# 信息源发现
# ═══════════════════════════════════════════════════════════════

def is_industry_related(text: str) -> tuple:
    """判断内容是否与行业相关，返回 (是否相关, 匹配的关键词)"""
    text_lower = text.lower()
    matched = []
    for kw in INDUSTRY_KEYWORDS:
        if kw.lower() in text_lower:
            matched.append(kw)
    return len(matched) >= 2, matched


def is_valid_source(url: str) -> bool:
    """判断URL是否是有效的信息源"""
    parsed = urlparse(url)
    domain = parsed.netloc.lower()

    # 排除搜索引擎、电商平台等
    for excluded in EXCLUDED_DOMAINS:
        if excluded in domain:
            return False

    # 排除无效URL
    if not parsed.scheme in ['http', 'https']:
        return False

    if len(url) > 200:
        return False

    return True


def crawl_links_from_page(url: str, html_content: str) -> Set[str]:
    """从页面提取外链"""
    links = set()

    # 简单的正则匹配（不依赖 BeautifulSoup）
    # 匹配 href="..." 和 href='...'
    href_patterns = re.findall(r'href=["\']([^"\']+)["\']', html_content, re.IGNORECASE)

    base_domain = urlparse(url).netloc.lower()

    for href in href_patterns:
        # 转换为绝对URL
        full_url = urljoin(url, href)

        # 只保留外链（不同域名）
        href_domain = urlparse(full_url).netloc.lower()
        if href_domain and href_domain != base_domain:
            if is_valid_source(full_url):
                links.add(full_url)

    return links


def evaluate_source(url: str) -> Dict:
    """
    评估信息源质量

    返回：
    - relevance_score: 相关性分数 (0-100)
    - quality_score: 质量分数 (0-100)
    - content_count: 预估内容数量
    """
    try:
        import httpx

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }

        response = httpx.get(url, headers=headers, timeout=15, follow_redirects=True)
        if response.status_code != 200:
            return {"relevance_score": 0, "quality_score": 0, "content_count": 0}

        html = response.text.lower()

        # 1. 相关性评估
        is_related, matched_keywords = is_industry_related(html)
        relevance_score = min(100, len(matched_keywords) * 15)

        # 2. 内容数量评估（基于页面中的新闻/文章链接数量）
        # 简单统计包含日期格式的链接数量
        date_patterns = re.findall(r'\d{4}[-/]\d{2}[-/]\d{2}|\d{6,8}', html)
        content_count = len(date_patterns)

        # 3. 质量评估
        quality_factors = []

        # 是否有新闻列表
        if any(x in html for x in ['新闻', '资讯', '行情', '动态', 'news', 'article']):
            quality_factors.append(20)

        # 是否有价格信息
        if any(x in html for x in ['价格', '报价', '行情', 'price', 'quote']):
            quality_factors.append(20)

        # 网站结构是否完整
        if '</html>' in html and len(html) > 5000:
            quality_factors.append(20)

        # 是否有更新时间
        if re.search(r'\d{4}[-/年]\d{1,2}[-/月]\d{1,2}', html):
            quality_factors.append(20)

        quality_score = sum(quality_factors)

        return {
            "relevance_score": relevance_score,
            "quality_score": quality_score,
            "content_count": content_count,
            "matched_keywords": matched_keywords,
        }

    except Exception as e:
        print(f"[信息源] 评估失败 {url}: {e}")
        return {"relevance_score": 0, "quality_score": 0, "content_count": 0}


def discover_new_sources(seed_url: str, max_sources: int = 10) -> List[Dict]:
    """
    从种子网站发现新的信息源

    Args:
        seed_url: 种子网站URL
        max_sources: 最大发现数量

    Returns:
        发现的新信息源列表
    """
    print(f"[信息源发现] 从 {seed_url} 发现新信息源...")

    discovered = []

    try:
        import httpx

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }

        response = httpx.get(seed_url, headers=headers, timeout=20, follow_redirects=True)
        if response.status_code != 200:
            print(f"[信息源发现] 请求失败: {response.status_code}")
            return discovered

        # 提取外链
        links = crawl_links_from_page(seed_url, response.text)
        print(f"[信息源发现] 发现 {len(links)} 个外链")

        # 评估每个外链
        for link in list(links)[:max_sources * 2]:  # 多评估一些，取最好的
            # 检查是否已存在
            with get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id FROM news_sources WHERE url = ?", (link,))
                if cursor.fetchone():
                    continue

            # 评估
            eval_result = evaluate_source(link)

            if eval_result["relevance_score"] >= 30 and eval_result["quality_score"] >= 30:
                parsed = urlparse(link)
                name = parsed.netloc.replace("www.", "").split(".")[0]

                source = {
                    "name": name,
                    "url": link,
                    "category": "自动发现",
                    "quality_score": eval_result["quality_score"],
                    "relevance_score": eval_result["relevance_score"],
                    "content_count": eval_result["content_count"],
                    "status": "pending",
                }

                # 存储到数据库
                if add_source(source):
                    discovered.append(source)
                    print(f"[信息源发现] 发现: {link} (相关:{eval_result['relevance_score']}, 质量:{eval_result['quality_score']})")

                if len(discovered) >= max_sources:
                    break

            # 礼貌爬取
            time.sleep(1)

    except Exception as e:
        print(f"[信息源发现] 错误: {e}")

    return discovered


def run_discovery(max_per_seed: int = 5):
    """运行完整的信息源发现流程"""
    print("=" * 50)
    print("开始信息源发现...")
    print("=" * 50)

    init_source_table()

    # 首先确保种子源在数据库中
    seed_curated_sources()

    # 从每个种子源发现新源
    total_discovered = 0
    for seed in SEED_SOURCES[:3]:  # 先用前3个种子源
        discovered = discover_new_sources(seed["url"], max_per_seed)
        total_discovered += len(discovered)
        time.sleep(2)  # 种子源之间的间隔

    print("=" * 50)
    print(f"信息源发现完成，共发现 {total_discovered} 个新源")

    # 显示待审核的信息源
    pending = get_pending_sources()
    if pending:
        print(f"\n待审核的信息源 ({len(pending)} 个):")
        for s in pending:
            print(f"  - {s['name']}: {s['url']}")
            print(f"    相关性: {s['relevance_score']}, 质量: {s['quality_score']}")


def seed_curated_sources() -> int:
    """写入人工精选的高质量网站源和微信公众号源。"""
    init_source_table()
    added = 0
    for seed in [*SEED_SOURCES, *WECHAT_SEED_SOURCES]:
        source = {
            **seed,
            "status": "active" if seed.get("source_type") != "wechat" else "pending",
            "quality_score": seed.get("quality_score", seed.get("authority", 70)),
            "relevance_score": seed.get("relevance_score", 70),
        }
        if add_source(source):
            added += 1
    return added


def add_source_manual(name: str, url: str, source_type: str = "web", category: str = "行业动态", notes: str = None) -> Dict:
    """手动添加新信息源（供管理后台调用）"""
    source = {
        "name": name,
        "url": url,
        "source_type": source_type,
        "category": category,
        "collect_method": "rss" if source_type == "rss" else "html",
        "status": "pending" if source_type == "wechat" else "active",
        "quality_score": 60,
        "relevance_score": 60,
        "notes": notes,
        "tags": [source_type, "manual"],
    }
    success = add_source(source)
    if success:
        return {"name": name, "url": url, "source_type": source_type, "message": "信息源已添加"}
    raise Exception("信息源添加失败（可能已存在）")


# ═══════════════════════════════════════════════════════════════
# 测试
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="信息源发现工具")
    parser.add_argument("--run", action="store_true", help="运行信息源发现")
    parser.add_argument("--list", action="store_true", help="列出所有信息源")
    parser.add_argument("--pending", action="store_true", help="列出待审核信息源")
    parser.add_argument("--seed-curated", action="store_true", help="写入精选行业网站和微信公众号源")

    args = parser.parse_args()

    init_source_table()

    if args.run:
        run_discovery()
    elif args.seed_curated:
        added = seed_curated_sources()
        print(f"已新增精选信息源 {added} 个")
    elif args.list:
        sources = get_active_sources()
        print(f"\n已启用的信息源 ({len(sources)} 个):")
        for s in sources:
            print(f"  [{s['category']}] {s['name']}: {s['url']}")
            print(f"    质量: {s['quality_score']}, 相关性: {s['relevance_score']}")
    elif args.pending:
        sources = get_pending_sources()
        print(f"\n待审核的信息源 ({len(sources)} 个):")
        for s in sources:
            print(f"  {s['name']}: {s['url']}")
            print(f"    质量: {s['quality_score']}, 相关性: {s['relevance_score']}")
    else:
        parser.print_help()
