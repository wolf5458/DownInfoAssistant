"""
DownInfoAssistant 数据库模块
轻量级 SQLite 存储 - 行情、新闻、知识

设计原则：
- 单文件数据库，零配置
- 最小化存储空间
- 快速查询
"""

import sqlite3
import os
import json
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any
from contextlib import contextmanager

def _default_db_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "downinfo.db")


DB_PATH = _default_db_path()


def get_db_path() -> str:
    """获取数据库路径，确保目录存在。

    生产默认使用仓库内置数据库；测试、预发或独立部署可通过
    DOWNINFO_DB_PATH 指向隔离的数据文件，避免端到端测试污染生产库。
    """
    db_path = os.getenv("DOWNINFO_DB_PATH") or DB_PATH
    db_dir = os.path.dirname(os.path.abspath(db_path))
    os.makedirs(db_dir, exist_ok=True)
    return db_path


@contextmanager
def get_connection():
    """获取数据库连接（上下文管理器）"""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db():
    """初始化数据库表结构"""
    with get_connection() as conn:
        cursor = conn.cursor()

        # ═════════════════════════════════════════════════════════
        # 行情数据表
        # ═════════════════════════════════════════════════════════
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS prices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                sku TEXT NOT NULL,
                standard TEXT NOT NULL,
                feather_type TEXT NOT NULL,
                specification INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                our_price REAL,
                algorithm TEXT,
                source_count INTEGER DEFAULT 1,
                fluctuation REAL DEFAULT 0,
                year_change REAL DEFAULT 0,
                source TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(date, sku, source)
            )
        """)

        # 索引：加速查询
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_prices_date ON prices(date)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_prices_sku ON prices(sku)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_prices_standard ON prices(standard)")

        # ═════════════════════════════════════════════════════════
        # 新闻数据表
        # ═════════════════════════════════════════════════════════
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS news (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                excerpt TEXT,
                content TEXT,
                category TEXT,
                source TEXT,
                source_url TEXT UNIQUE,
                tags TEXT,
                published_at TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_news_published ON news(published_at)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_news_category ON news(category)")
        _ensure_column(cursor, "news", "relevance_score", "REAL DEFAULT 0")
        _ensure_column(cursor, "news", "quality_score", "REAL DEFAULT 0")
        _ensure_column(cursor, "news", "impact_direction", "TEXT")
        _ensure_column(cursor, "news", "impact_intensity", "TEXT")
        _ensure_column(cursor, "news", "impact_targets", "TEXT")
        _ensure_column(cursor, "news", "event_type", "TEXT")
        _ensure_column(cursor, "news", "score_detail", "TEXT")
        _ensure_column(cursor, "news", "content_hash", "TEXT")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_news_relevance ON news(relevance_score)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_news_content_hash ON news(content_hash)")

        # ═════════════════════════════════════════════════════════
        # 专业知识表
        # ═════════════════════════════════════════════════════════
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS knowledge (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT,
                category TEXT,
                tags TEXT,
                source TEXT,
                source_url TEXT,
                updated_at TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_category ON knowledge(category)")

        # ═════════════════════════════════════════════════════════
        # 微信/外部文章 URL 队列
        # ═════════════════════════════════════════════════════════
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS news_url_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE NOT NULL,
                platform TEXT DEFAULT 'wechat',
                source_name TEXT,
                task_type TEXT DEFAULT 'article',
                status TEXT DEFAULT 'pending',
                priority INTEGER DEFAULT 0,
                attempts INTEGER DEFAULT 0,
                last_error TEXT,
                article_id INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_news_url_queue_status ON news_url_queue(status)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_news_url_queue_platform ON news_url_queue(platform)")
        _ensure_column(cursor, "news_url_queue", "task_type", "TEXT DEFAULT 'article'")

        # ═════════════════════════════════════════════════════════
        # 流水线运行记录表
        # ═════════════════════════════════════════════════════════
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                finished_at TIMESTAMP,
                status TEXT DEFAULT 'running',
                hours INTEGER,
                ai_enabled BOOLEAN,
                seed_added BOOLEAN DEFAULT 0,
                inserted INTEGER DEFAULT 0,
                wechat_task_result TEXT,
                wechat_result TEXT,
                deduped INTEGER DEFAULT 0,
                rescored INTEGER DEFAULT 0,
                source_metrics_updated BOOLEAN DEFAULT 0,
                maintenance TEXT,
                health TEXT,
                fresh_status TEXT,
                error TEXT
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_pipeline_runs_started ON pipeline_runs(started_at)")

        # ═════════════════════════════════════════════════════════
        # 人工反馈记录表
        # ═════════════════════════════════════════════════════════
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS human_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                feedback_type TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_id INTEGER NOT NULL,
                reason TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                processed_at TEXT,
                status TEXT DEFAULT 'pending'
            )
        """)

        # ═════════════════════════════════════════════════════════
        # 算法更新日志表
        # ═════════════════════════════════════════════════════════
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS algorithm_update_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                update_type TEXT NOT NULL,
                target TEXT,
                before_value TEXT,
                after_value TEXT,
                reason TEXT,
                feedback_count INTEGER DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)

        conn.commit()
        print(f"✓ 数据库初始化完成: {get_db_path()}")


def _ensure_column(cursor, table: str, column: str, definition: str):
    """SQLite 轻量迁移：缺列时追加列。"""
    cursor.execute(f"PRAGMA table_info({table})")
    columns = {row[1] for row in cursor.fetchall()}
    if column not in columns:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


# ═══════════════════════════════════════════════════════════════
# 行情数据操作
# ═══════════════════════════════════════════════════════════════

def insert_price(data: Dict) -> int:
    """插入单条行情数据"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO prices
            (date, sku, standard, feather_type, specification, unit_price,
             our_price, algorithm, source_count, fluctuation, year_change, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data['date'], data['sku'], data['standard'], data['featherType'],
            data['specification'], data['unitPrice'], data.get('ourPrice'),
            data.get('algorithm'), data.get('sourceCount', 1),
            data.get('sevenDayFluctuation', 0), data.get('comparedLastYear', 0),
            data.get('source')
        ))
        conn.commit()
        return cursor.lastrowid


def insert_prices_batch(prices: List[Dict]):
    """批量插入行情数据"""
    with get_connection() as conn:
        cursor = conn.cursor()
        for data in prices:
            cursor.execute("""
                INSERT OR REPLACE INTO prices
                (date, sku, standard, feather_type, specification, unit_price,
                 our_price, algorithm, source_count, fluctuation, year_change, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                data['date'], data['sku'], data['standard'], data['featherType'],
                data['specification'], data['unitPrice'], data.get('ourPrice'),
                data.get('algorithm'), data.get('sourceCount', 1),
                data.get('sevenDayFluctuation', 0), data.get('comparedLastYear', 0),
                data.get('source')
            ))
        conn.commit()


def get_prices_by_date(date: str) -> List[Dict]:
    """获取指定日期的所有行情"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM prices WHERE date = ? ORDER BY standard, feather_type, specification DESC
        """, (date,))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def get_prices_by_sku(sku: str, days: int = 30) -> List[Dict]:
    """获取指定 SKU 的历史价格"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT date, unit_price, our_price, fluctuation, source
            FROM prices
            WHERE sku = ?
            ORDER BY date DESC
            LIMIT ?
        """, (sku, days))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def get_price_for_fluctuation(
    sku: str,
    source: str,
    date: str,
    days_ago: int = 7,
    tolerance_days: int = 4,
    max_lookback_days: int = 21,
) -> Optional[float]:
    """
    获取指定 SKU、源、日期之前 N 天附近的价格，用于计算涨跌幅。

    采集存在天然空档（周末、节假日、源延迟），严格 `date - days_ago` 命中率太低。
    我们改为在 `[date - days_ago - tolerance, date - days_ago + tolerance]` 之间
    查找最接近目标日的一条；若仍空，再回退到 `[date - max_lookback, date - 1]`
    内最近的一条（保底，确保有趋势信号）。

    Args:
        sku: SKU 编码
        source: 数据源 ('cn_down', 'cfd', 'downmall', 'weighted')
        date: 当前日期 (YYYY-MM-DD)
        days_ago: 期望往前多少天 (默认7天)
        tolerance_days: 围绕目标日允许的左右浮动 (默认 ±4 天)
        max_lookback_days: 兜底回看最大天数 (默认 21 天)

    Returns:
        历史价格，如果没有则返回 None
    """
    try:
        current = datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        return None

    target = (current - timedelta(days=days_ago)).strftime("%Y-%m-%d")
    window_start = (current - timedelta(days=days_ago + tolerance_days)).strftime("%Y-%m-%d")
    window_end = (current - timedelta(days=max(1, days_ago - tolerance_days))).strftime("%Y-%m-%d")
    fallback_start = (current - timedelta(days=max_lookback_days)).strftime("%Y-%m-%d")
    fallback_end = (current - timedelta(days=1)).strftime("%Y-%m-%d")

    with get_connection() as conn:
        cursor = conn.cursor()
        # 优先取目标窗口内距离目标日最近的一条
        cursor.execute(
            """
            SELECT unit_price, date FROM prices
            WHERE sku = ? AND source = ?
              AND date >= ? AND date <= ?
            ORDER BY ABS(julianday(date) - julianday(?)) ASC
            LIMIT 1
            """,
            (sku, source, window_start, window_end, target),
        )
        row = cursor.fetchone()
        if row:
            return row['unit_price']

        # 兜底：回看 max_lookback_days 内最近一条历史价
        cursor.execute(
            """
            SELECT unit_price FROM prices
            WHERE sku = ? AND source = ?
              AND date >= ? AND date <= ?
            ORDER BY date DESC
            LIMIT 1
            """,
            (sku, source, fallback_start, fallback_end),
        )
        row = cursor.fetchone()
        return row['unit_price'] if row else None


def get_latest_source_price_before(
    sku: str,
    source: str,
    before_date: str,
    max_age_days: int = 1,
) -> Optional[Dict]:
    """
    获取某 SKU 某来源在指定日期之前的最近价格。

    用于综合报价缺源回补：如果某个来源今天延迟或缺失，允许使用该来源前一日价格参与计算。
    """
    try:
        before = datetime.strptime(before_date, "%Y-%m-%d")
        min_date = (before - timedelta(days=max_age_days)).strftime("%Y-%m-%d")
    except ValueError:
        return None

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT date, sku, standard, feather_type, specification, unit_price, source
            FROM prices
            WHERE sku = ?
              AND source = ?
              AND source != 'weighted'
              AND date < ?
              AND date >= ?
            ORDER BY date DESC
            LIMIT 1
        """, (sku, source, before_date, min_date))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_recent_sources_for_sku(
    sku: str,
    before_date: str,
    lookback_days: int = 14,
) -> List[str]:
    """获取某 SKU 近期出现过的原始数据源，用于判断该 SKU 理应有哪些来源。"""
    try:
        before = datetime.strptime(before_date, "%Y-%m-%d")
        min_date = (before - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
    except ValueError:
        return []

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT source
            FROM prices
            WHERE sku = ?
              AND source != 'weighted'
              AND date < ?
              AND date >= ?
            ORDER BY source
        """, (sku, before_date, min_date))
        return [row['source'] for row in cursor.fetchall()]


def get_recent_skus_before(before_date: str, lookback_days: int = 14) -> List[str]:
    """获取指定日期前近期出现过的 SKU，用于整日缺失时仍可做短期回补。"""
    try:
        before = datetime.strptime(before_date, "%Y-%m-%d")
        min_date = (before - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
    except ValueError:
        return []

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT sku
            FROM prices
            WHERE source != 'weighted'
              AND date < ?
              AND date >= ?
            ORDER BY sku
        """, (before_date, min_date))
        return [row['sku'] for row in cursor.fetchall()]


def calculate_fluctuation(
    sku: str,
    current_price: float,
    current_date: str,
    days_ago: int = 7,
) -> Optional[float]:
    """
    实时计算涨跌幅（不依赖存储的 fluctuation 值）。

    这是解决涨跌幅问题的根本方案：
    - 不依赖存储的 fluctuation（可能陈旧或为 0）
    - 实时从数据库获取历史价格计算
    - 优先使用 weighted 源（最完整），其次使用任意源

    Args:
        sku: SKU 编码
        current_price: 当前价格
        current_date: 当前日期 (YYYY-MM-DD)
        days_ago: 计算多少天前的涨跌幅 (默认 7 天)

    Returns:
        涨跌幅百分比，正数表示上涨，负数表示下跌，None 表示无法计算
    """
    if not current_price or current_price <= 0:
        return None

    # 优先从 weighted 源获取历史价格（数据最完整）
    historical_price = get_price_for_fluctuation(sku, "weighted", current_date, days_ago)

    # 如果 weighted 没有数据，尝试从其他源获取
    if historical_price is None:
        # 获取该 SKU 有数据的所有源
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT DISTINCT source FROM prices
                WHERE sku = ? AND source != 'weighted'
                ORDER BY source
            """, (sku,))
            sources = [row['source'] for row in cursor.fetchall()]

        for source in sources:
            historical_price = get_price_for_fluctuation(sku, source, current_date, days_ago)
            if historical_price is not None:
                break

    if historical_price is None or historical_price <= 0:
        return None

    # 计算涨跌幅: (current - historical) / historical * 100
    fluctuation = (current_price - historical_price) / historical_price * 100
    return round(fluctuation, 1)


def batch_calculate_fluctuations(
    sku_prices: List[Dict],
    date: str,
    days_ago: int = 7,
) -> Dict[str, float]:
    """
    批量计算多个 SKU 的涨跌幅。

    Args:
        sku_prices: SKU 价格列表，每个元素包含 {'sku': str, 'price': float}
        date: 当前日期
        days_ago: 计算多少天前的涨跌幅

    Returns:
        {sku: fluctuation} 字典
    """
    result = {}
    for item in sku_prices:
        sku = item.get('sku')
        price = item.get('price') or item.get('unit_price') or item.get('our_price')
        if sku and price:
            fluctuation = calculate_fluctuation(sku, price, date, days_ago)
            result[sku] = fluctuation if fluctuation is not None else 0.0
    return result


def update_fluctuation(sku: str, source: str, date: str, fluctuation: float):
    """更新指定记录的涨跌幅"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE prices SET fluctuation = ?
            WHERE sku = ? AND source = ? AND date = ?
        """, (fluctuation, sku, source, date))
        conn.commit()


def get_latest_date() -> Optional[str]:
    """获取最新数据日期"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT MAX(date) as max_date FROM prices")
        row = cursor.fetchone()
        return row['max_date'] if row else None


def get_available_dates(limit: int = 30) -> List[str]:
    """获取可用日期列表"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT date FROM prices
            ORDER BY date DESC LIMIT ?
        """, (limit,))
        rows = cursor.fetchall()
        return [row['date'] for row in rows]


def get_source_latest_dates() -> Dict[str, str]:
    """获取各数据源的最新日期"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT source, MAX(date) as latest_date FROM prices
            WHERE source != 'weighted'
            GROUP BY source
        """)
        rows = cursor.fetchall()
        return {row['source']: row['latest_date'] for row in rows}


# ═══════════════════════════════════════════════════════════════
# 新闻数据操作
# ═══════════════════════════════════════════════════════════════

def insert_news(data: Dict) -> int:
    """插入新闻"""
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            content_hash = data.get('content_hash')
            if content_hash:
                cursor.execute("SELECT id FROM news WHERE content_hash = ? LIMIT 1", (content_hash,))
                if cursor.fetchone():
                    return 0

            cursor.execute("""
                SELECT id FROM news
                WHERE title = ?
                  AND COALESCE(source, '') = COALESCE(?, '')
                  AND COALESCE(published_at, '') = COALESCE(?, '')
                LIMIT 1
            """, (
                data['title'],
                data.get('source'),
                data.get('published_at'),
            ))
            if cursor.fetchone():
                return 0

            cursor.execute("""
                INSERT INTO news (
                    title, excerpt, content, category, source, source_url, tags, published_at,
                    relevance_score, quality_score, impact_direction, impact_intensity,
                    impact_targets, event_type, score_detail, content_hash
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                data['title'], data.get('excerpt'), data.get('content'),
                data.get('category'), data.get('source'), data.get('source_url'),
                data.get('tags'), data.get('published_at'),
                data.get('relevance_score', 0), data.get('quality_score', 0),
                data.get('impact_direction'), data.get('impact_intensity'),
                data.get('impact_targets'), data.get('event_type'),
                data.get('score_detail'), data.get('content_hash'),
            ))
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            # 已存在，跳过
            return 0


def insert_news_batch(news_list: List[Dict]):
    """批量插入新闻"""
    inserted = 0
    with get_connection() as conn:
        cursor = conn.cursor()
        for data in news_list:
            try:
                cursor.execute("""
                    INSERT INTO news (
                        title, excerpt, content, category, source, source_url, tags, published_at,
                        relevance_score, quality_score, impact_direction, impact_intensity,
                        impact_targets, event_type, score_detail, content_hash
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    data['title'], data.get('excerpt'), data.get('content'),
                    data.get('category'), data.get('source'), data.get('source_url'),
                    data.get('tags'), data.get('published_at'),
                    data.get('relevance_score', 0), data.get('quality_score', 0),
                    data.get('impact_direction'), data.get('impact_intensity'),
                    data.get('impact_targets'), data.get('event_type'),
                    data.get('score_detail'), data.get('content_hash'),
                ))
                inserted += 1
            except sqlite3.IntegrityError:
                continue
        conn.commit()
    return inserted


def get_news(limit: int = 50, category: str = None) -> List[Dict]:
    """获取新闻列表"""
    with get_connection() as conn:
        cursor = conn.cursor()
        if category:
            cursor.execute("""
                SELECT * FROM news
                WHERE category = ?
                ORDER BY published_at DESC
                LIMIT ?
            """, (category, limit))
        else:
            cursor.execute("""
                SELECT * FROM news
                ORDER BY published_at DESC
                LIMIT ?
            """, (limit,))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


# ═══════════════════════════════════════════════════════════════
# URL 队列操作
# ═══════════════════════════════════════════════════════════════

def enqueue_news_urls(
    urls: List[str],
    platform: str = "wechat",
    source_name: str = None,
    priority: int = 0,
    task_type: str = "article",
) -> Dict:
    """批量加入外部文章 URL 队列。"""
    inserted = 0
    skipped = 0
    reactivated = 0
    with get_connection() as conn:
        cursor = conn.cursor()
        for url in urls:
            clean_url = (url or "").strip()
            if not clean_url:
                continue
            cursor.execute("""
                INSERT OR IGNORE INTO news_url_queue
                (url, platform, source_name, task_type, status, priority, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'pending', ?, ?, ?)
            """, (
                clean_url,
                platform,
                source_name,
                task_type,
                priority,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ))
            if cursor.rowcount:
                inserted += 1
            else:
                if task_type == "source_discovery":
                    cursor.execute("""
                        UPDATE news_url_queue
                        SET status = 'pending',
                            last_error = NULL,
                            updated_at = ?
                        WHERE url = ?
                          AND task_type = 'source_discovery'
                          AND status IN ('needs_url', 'failed', 'done')
                    """, (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), clean_url))
                    if cursor.rowcount:
                        reactivated += 1
                    else:
                        skipped += 1
                else:
                    skipped += 1
        conn.commit()
    return {"inserted": inserted, "skipped": skipped, "reactivated": reactivated}


def get_news_url_queue(status: str = None, limit: int = 50) -> List[Dict]:
    """获取 URL 队列。"""
    with get_connection() as conn:
        cursor = conn.cursor()
        if status:
            cursor.execute("""
                SELECT * FROM news_url_queue
                WHERE status = ?
                ORDER BY CASE WHEN task_type = 'article' THEN 0 ELSE 1 END,
                         priority DESC,
                         created_at ASC
                LIMIT ?
            """, (status, limit))
        else:
            cursor.execute("""
                SELECT * FROM news_url_queue
                ORDER BY created_at DESC
                LIMIT ?
            """, (limit,))
        return [dict(row) for row in cursor.fetchall()]


def update_news_url_queue_item(queue_id: int, **fields):
    """更新 URL 队列条目。"""
    if not fields:
        return
    fields["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    columns = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [queue_id]
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE news_url_queue SET {columns} WHERE id = ?", values)
        conn.commit()


# ═══════════════════════════════════════════════════════════════
# 知识数据操作
# ═══════════════════════════════════════════════════════════════

def insert_knowledge(data: Dict) -> int:
    """插入知识条目"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO knowledge (title, content, category, tags, source, source_url, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            data['title'], data.get('content'), data.get('category'),
            data.get('tags'), data.get('source'), data.get('source_url'),
            data.get('updated_at', datetime.now().strftime('%Y-%m-%d'))
        ))
        conn.commit()
        return cursor.lastrowid


def get_knowledge(category: str = None, limit: int = 100) -> List[Dict]:
    """获取知识列表（按ID倒序，返回最新条目）"""
    with get_connection() as conn:
        cursor = conn.cursor()
        if category:
            cursor.execute("""
                SELECT * FROM knowledge
                WHERE category = ?
                ORDER BY id DESC
                LIMIT ?
            """, (category, limit))
        else:
            cursor.execute("""
                SELECT * FROM knowledge
                ORDER BY id DESC
                LIMIT ?
            """, (limit,))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def update_knowledge(id: int, data: Dict) -> int:
    """更新知识条目"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE knowledge
            SET title = ?, content = ?, category = ?, tags = ?, source = ?, source_url = ?, updated_at = ?
            WHERE id = ?
        """, (
            data['title'], data.get('content'), data.get('category'),
            data.get('tags'), data.get('source'), data.get('source_url'),
            data.get('updated_at', datetime.now().strftime('%Y-%m-%d')),
            id,
        ))
        conn.commit()
        return cursor.rowcount


def delete_knowledge(id: int) -> int:
    """删除知识条目"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM knowledge WHERE id = ?", (id,))
        conn.commit()
        return cursor.rowcount


# ═══════════════════════════════════════════════════════════════
# 流水线运行记录表
# ═══════════════════════════════════════════════════════════════

def insert_pipeline_run(run: Dict) -> int:
    """插入一条流水线运行记录"""
    def count_metric(value: Any, preferred_keys: tuple = ("deleted", "updated", "inserted", "success")) -> int:
        if isinstance(value, dict):
            for key in preferred_keys:
                if isinstance(value.get(key), (int, float)):
                    return int(value.get(key) or 0)
            return 0
        if isinstance(value, (int, float)):
            return int(value)
        return 0

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO pipeline_runs
                (started_at, finished_at, status, hours, ai_enabled,
                 seed_added, inserted, wechat_task_result, wechat_result,
                 deduped, rescored, source_metrics_updated, maintenance,
                 health, fresh_status, error)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            run.get("started_at"),
            run.get("finished_at"),
            run.get("status", "running"),
            run.get("hours"),
            run.get("ai_enabled"),
            run.get("seed_added"),
            count_metric(run.get("inserted")),
            json.dumps(run.get("wechat_task_result"), ensure_ascii=False) if run.get("wechat_task_result") else None,
            json.dumps(run.get("wechat_result"), ensure_ascii=False) if run.get("wechat_result") else None,
            count_metric(run.get("deduped"), ("deleted", "canonicalized")),
            count_metric(run.get("rescored"), ("updated", "deleted", "checked")),
            count_metric(run.get("source_metrics_updated")),
            json.dumps(run.get("maintenance"), ensure_ascii=False) if run.get("maintenance") else None,
            json.dumps(run.get("health"), ensure_ascii=False) if run.get("health") else None,
            json.dumps(run.get("fresh_status"), ensure_ascii=False) if run.get("fresh_status") else None,
            run.get("error"),
        ))
        conn.commit()
        return cursor.lastrowid


def update_pipeline_run(run_id: int, **kwargs) -> bool:
    """更新流水线运行记录"""
    with get_connection() as conn:
        cursor = conn.cursor()
        allowed = {"finished_at", "status", "seed_added", "inserted",
                   "wechat_task_result", "wechat_result", "deduped", "rescored",
                   "source_metrics_updated", "maintenance", "health",
                   "fresh_status", "error"}
        fields = {k: v for k, v in kwargs.items() if k in allowed}
        if not fields:
            return False
        set_clause = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [run_id]
        cursor.execute(f"UPDATE pipeline_runs SET {set_clause} WHERE id = ?", values)
        conn.commit()
        return cursor.rowcount > 0


def get_pipeline_runs(limit: int = 20) -> List[Dict]:
    """获取最近的流水线运行记录"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM pipeline_runs
            ORDER BY id DESC
            LIMIT ?
        """, (limit,))
        rows = cursor.fetchall()
        results = []
        for row in rows:
            d = dict(row)
            for key in ("wechat_task_result", "wechat_result", "maintenance", "health", "fresh_status"):
                if d.get(key):
                    try:
                        d[key] = json.loads(d[key])
                    except Exception:
                        pass
            results.append(d)
        return results


def get_latest_pipeline_run() -> Optional[Dict]:
    """获取最近一次流水线运行记录"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM pipeline_runs ORDER BY id DESC LIMIT 1
        """)
        row = cursor.fetchone()
        if not row:
            return None
        d = dict(row)
        for key in ("wechat_task_result", "wechat_result", "maintenance", "health", "fresh_status"):
            if d.get(key):
                try:
                    d[key] = json.loads(d[key])
                except Exception:
                    pass
        return d


def get_pipeline_stats(days: int = 7) -> Dict:
    """获取最近 N 天的流水线统计"""
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT
                COUNT(*) AS total_runs,
                SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success_runs,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed_runs,
                SUM(inserted) AS total_inserted,
                AVG(inserted) AS avg_inserted,
                MAX(inserted) AS max_inserted,
                SUM(deduped) AS total_deduped,
                SUM(rescored) AS total_rescored
            FROM pipeline_runs
            WHERE date(started_at) >= date(?)
        """, (cutoff,))
        stats = dict(cursor.fetchone())
        # 计算成功率
        total = stats.get("total_runs") or 0
        success = stats.get("success_runs") or 0
        stats["success_rate"] = round(success / total * 100, 1) if total > 0 else 0
        return stats


# ═══════════════════════════════════════════════════════════════
# 初始化入口
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    init_db()
    print("\n数据库表结构：")
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cursor.fetchall()
        for table in tables:
            print(f"  - {table['name']}")
