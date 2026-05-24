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
from datetime import datetime
from typing import List, Dict, Optional, Any
from contextlib import contextmanager

# 数据库文件路径
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "downinfo.db")


def get_db_path() -> str:
    """获取数据库路径，确保目录存在"""
    db_dir = os.path.dirname(DB_PATH)
    os.makedirs(db_dir, exist_ok=True)
    return DB_PATH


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

        conn.commit()
        print(f"✓ 数据库初始化完成: {get_db_path()}")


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


def get_price_for_fluctuation(sku: str, source: str, date: str, days_ago: int = 7) -> Optional[float]:
    """
    获取指定 SKU、源、日期之前 N 天的价格，用于计算涨跌幅

    Args:
        sku: SKU 编码
        source: 数据源 ('cn_down', 'cfd', 'downmall', 'weighted')
        date: 当前日期 (YYYY-MM-DD)
        days_ago: 往前多少天 (默认7天)

    Returns:
        历史价格，如果没有则返回 None
    """
    from datetime import datetime, timedelta

    try:
        target_date = (datetime.strptime(date, "%Y-%m-%d") - timedelta(days=days_ago)).strftime("%Y-%m-%d")
    except ValueError:
        return None

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT unit_price FROM prices
            WHERE sku = ? AND source = ? AND date = ?
        """, (sku, source, target_date))
        row = cursor.fetchone()
        return row['unit_price'] if row else None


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


# ═══════════════════════════════════════════════════════════════
# 新闻数据操作
# ═══════════════════════════════════════════════════════════════

def insert_news(data: Dict) -> int:
    """插入新闻"""
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO news (title, excerpt, content, category, source, source_url, tags, published_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                data['title'], data.get('excerpt'), data.get('content'),
                data.get('category'), data.get('source'), data.get('source_url'),
                data.get('tags'), data.get('published_at')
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
                    INSERT INTO news (title, excerpt, content, category, source, source_url, tags, published_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    data['title'], data.get('excerpt'), data.get('content'),
                    data.get('category'), data.get('source'), data.get('source_url'),
                    data.get('tags'), data.get('published_at')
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
    """获取知识列表"""
    with get_connection() as conn:
        cursor = conn.cursor()
        if category:
            cursor.execute("""
                SELECT * FROM knowledge
                WHERE category = ?
                ORDER BY updated_at DESC
                LIMIT ?
            """, (category, limit))
        else:
            cursor.execute("""
                SELECT * FROM knowledge
                ORDER BY updated_at DESC
                LIMIT ?
            """, (limit,))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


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
