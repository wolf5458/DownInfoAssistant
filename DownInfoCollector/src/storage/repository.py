"""
SQLite 存储实现

提供数据的持久化存储，包括文章、任务、日志等。
"""

import sqlite3
import json
import os
from datetime import datetime
from typing import Optional, List, Dict, Any
from pathlib import Path
from contextlib import contextmanager

from .models import Article, CrawlingTask, CrawlingLog, Platform


class SQLiteStorage:
    """SQLite 存储实现"""

    def __init__(self, db_path: str = "data/collector.db"):
        """
        初始化存储

        Args:
            db_path: 数据库文件路径
        """
        self.db_path = db_path
        self._db_error = None
        self._ensure_db_path()
        if self._db_error:
            return
        self._init_tables()

    def _ensure_db_path(self):
        """确保数据库目录存在"""
        try:
            db_dir = os.path.dirname(self.db_path)
            if db_dir:
                os.makedirs(db_dir, exist_ok=True)
        except (OSError, PermissionError) as e:
            # 记录错误但不抛出异常，让后续操作失败时再处理
            print(f"[Storage] 无法创建数据库目录: {e}")
            self._db_error = str(e)

    def _init_tables(self):
        """初始化数据库表"""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # 文章表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS articles (
                    id TEXT PRIMARY KEY,
                    platform TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    source_url TEXT NOT NULL,

                    title TEXT,
                    content TEXT NOT NULL,
                    content_type TEXT DEFAULT 'article',
                    summary TEXT,

                    images TEXT DEFAULT '[]',
                    videos TEXT DEFAULT '[]',

                    author_id TEXT,
                    author_name TEXT,
                    author_avatar TEXT,

                    view_count INTEGER,
                    like_count INTEGER,
                    comment_count INTEGER,
                    share_count INTEGER,

                    published_at TIMESTAMP NOT NULL,
                    crawled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                    relevance_score REAL DEFAULT 0.0,
                    categories TEXT DEFAULT '[]',
                    keywords TEXT DEFAULT '[]',

                    content_hash TEXT NOT NULL,

                    raw_data TEXT,

                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # 创建索引
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_articles_platform ON articles(platform)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_articles_published_at ON articles(published_at DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_articles_relevance ON articles(relevance_score DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_articles_content_hash ON articles(content_hash)")

            # 内容哈希去重表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS content_hashes (
                    content_hash TEXT PRIMARY KEY,
                    article_id TEXT REFERENCES articles(id),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # 爬取任务表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS crawling_tasks (
                    id TEXT PRIMARY KEY,
                    platform TEXT NOT NULL,
                    task_type TEXT NOT NULL,
                    params TEXT DEFAULT '{}',
                    schedule TEXT DEFAULT '0 * * * *',
                    last_run TIMESTAMP,
                    next_run TIMESTAMP,
                    status TEXT DEFAULT 'active',
                    priority INTEGER DEFAULT 5,

                    total_runs INTEGER DEFAULT 0,
                    success_runs INTEGER DEFAULT 0,
                    failed_runs INTEGER DEFAULT 0,
                    last_items_count INTEGER DEFAULT 0,

                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # 爬取日志表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS crawling_logs (
                    id TEXT PRIMARY KEY,
                    task_id TEXT REFERENCES crawling_tasks(id),
                    started_at TIMESTAMP NOT NULL,
                    finished_at TIMESTAMP,
                    status TEXT NOT NULL,

                    items_found INTEGER DEFAULT 0,
                    items_saved INTEGER DEFAULT 0,
                    items_duplicated INTEGER DEFAULT 0,
                    items_filtered INTEGER DEFAULT 0,

                    error_message TEXT,
                    error_stack TEXT,
                    duration_seconds REAL,

                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.commit()

    @contextmanager
    def _get_connection(self):
        """获取数据库连接（上下文管理器）"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    # ========== 文章操作 ==========

    def save_article(self, article: Article) -> bool:
        """
        保存文章

        Args:
            article: 文章对象

        Returns:
            是否保存成功（如果已存在则返回False）
        """
        # 先检查是否已存在
        if self.exists_by_hash(article.content_hash):
            return False

        with self._get_connection() as conn:
            cursor = conn.cursor()

            try:
                cursor.execute("""
                    INSERT INTO articles (
                        id, platform, source_id, source_url,
                        title, content, content_type, summary,
                        images, videos,
                        author_id, author_name, author_avatar,
                        view_count, like_count, comment_count, share_count,
                        published_at, crawled_at, updated_at,
                        relevance_score, categories, keywords,
                        content_hash, raw_data
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    article.id,
                    article.platform.value,
                    article.source_id,
                    article.source_url,
                    article.title,
                    article.content,
                    article.content_type.value,
                    article.summary,
                    json.dumps(article.images, ensure_ascii=False),
                    json.dumps(article.videos, ensure_ascii=False),
                    article.author_id,
                    article.author_name,
                    article.author_avatar,
                    article.view_count,
                    article.like_count,
                    article.comment_count,
                    article.share_count,
                    article.published_at.isoformat(),
                    article.crawled_at.isoformat(),
                    article.updated_at.isoformat(),
                    article.relevance_score,
                    json.dumps(article.categories, ensure_ascii=False),
                    json.dumps(article.keywords, ensure_ascii=False),
                    article.content_hash,
                    json.dumps(article.raw_data, ensure_ascii=False) if article.raw_data else None,
                ))

                # 记录哈希
                cursor.execute("""
                    INSERT INTO content_hashes (content_hash, article_id)
                    VALUES (?, ?)
                """, (article.content_hash, article.id))

                conn.commit()
                return True

            except sqlite3.IntegrityError:
                # 主键冲突（已存在）
                return False

    def save_articles(self, articles: List[Article]) -> int:
        """
        批量保存文章

        Args:
            articles: 文章列表

        Returns:
            成功保存的数量
        """
        saved = 0
        for article in articles:
            if self.save_article(article):
                saved += 1
        return saved

    def exists_by_hash(self, content_hash: str) -> bool:
        """检查内容哈希是否已存在"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM content_hashes WHERE content_hash = ?", (content_hash,))
            return cursor.fetchone() is not None

    def get_article(self, article_id: str) -> Optional[Article]:
        """获取单篇文章"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM articles WHERE id = ?", (article_id,))
            row = cursor.fetchone()
            if row:
                return self._row_to_article(row)
            return None

    def get_articles(
        self,
        platform: Optional[Platform] = None,
        min_relevance: float = 0.0,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        keywords: Optional[List[str]] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[Article]:
        """
        查询文章列表

        Args:
            platform: 平台过滤
            min_relevance: 最低相关性分数
            start_date: 开始日期
            end_date: 结束日期
            keywords: 关键词过滤
            limit: 返回数量
            offset: 偏移量

        Returns:
            文章列表
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()

            sql = "SELECT * FROM articles WHERE 1=1"
            params = []

            if platform:
                sql += " AND platform = ?"
                params.append(platform.value)

            if min_relevance > 0:
                sql += " AND relevance_score >= ?"
                params.append(min_relevance)

            if start_date:
                sql += " AND published_at >= ?"
                params.append(start_date.isoformat())

            if end_date:
                sql += " AND published_at <= ?"
                params.append(end_date.isoformat())

            sql += " ORDER BY published_at DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])

            cursor.execute(sql, params)
            rows = cursor.fetchall()
            return [self._row_to_article(row) for row in rows]

    def search_articles(self, query: str, limit: int = 20) -> List[Article]:
        """全文搜索文章"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM articles
                WHERE title LIKE ? OR content LIKE ?
                ORDER BY published_at DESC
                LIMIT ?
            """, (f"%{query}%", f"%{query}%", limit))
            rows = cursor.fetchall()
            return [self._row_to_article(row) for row in rows]

    def count_articles(
        self,
        platform: Optional[Platform] = None,
        min_relevance: float = 0.0,
    ) -> int:
        """统计文章数量"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            sql = "SELECT COUNT(*) FROM articles WHERE 1=1"
            params = []

            if platform:
                sql += " AND platform = ?"
                params.append(platform.value)

            if min_relevance > 0:
                sql += " AND relevance_score >= ?"
                params.append(min_relevance)

            cursor.execute(sql, params)
            return cursor.fetchone()[0]

    def _row_to_article(self, row: sqlite3.Row) -> Article:
        """将数据库行转换为Article对象"""
        return Article(
            id=row["id"],
            platform=Platform(row["platform"]),
            source_id=row["source_id"],
            source_url=row["source_url"],
            title=row["title"],
            content=row["content"],
            content_type=row["content_type"],
            summary=row["summary"],
            images=json.loads(row["images"]) if row["images"] else [],
            videos=json.loads(row["videos"]) if row["videos"] else [],
            author_id=row["author_id"],
            author_name=row["author_name"],
            author_avatar=row["author_avatar"],
            view_count=row["view_count"],
            like_count=row["like_count"],
            comment_count=row["comment_count"],
            share_count=row["share_count"],
            published_at=datetime.fromisoformat(row["published_at"]),
            crawled_at=datetime.fromisoformat(row["crawled_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            relevance_score=row["relevance_score"],
            categories=json.loads(row["categories"]) if row["categories"] else [],
            keywords=json.loads(row["keywords"]) if row["keywords"] else [],
            content_hash=row["content_hash"],
            raw_data=json.loads(row["raw_data"]) if row["raw_data"] else None,
        )

    # ========== 任务操作 ==========

    def save_task(self, task: CrawlingTask) -> bool:
        """保存任务"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO crawling_tasks (
                    id, platform, task_type, params, schedule,
                    last_run, next_run, status, priority,
                    total_runs, success_runs, failed_runs, last_items_count,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (
                task.id,
                task.platform.value,
                task.task_type,
                json.dumps(task.params, ensure_ascii=False),
                task.schedule,
                task.last_run.isoformat() if task.last_run else None,
                task.next_run.isoformat() if task.next_run else None,
                task.status,
                task.priority,
                task.total_runs,
                task.success_runs,
                task.failed_runs,
                task.last_items_count,
            ))
            conn.commit()
            return True

    def get_task(self, task_id: str) -> Optional[CrawlingTask]:
        """获取任务"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM crawling_tasks WHERE id = ?", (task_id,))
            row = cursor.fetchone()
            if row:
                return CrawlingTask(
                    id=row["id"],
                    platform=Platform(row["platform"]),
                    task_type=row["task_type"],
                    params=json.loads(row["params"]) if row["params"] else {},
                    schedule=row["schedule"],
                    last_run=datetime.fromisoformat(row["last_run"]) if row["last_run"] else None,
                    next_run=datetime.fromisoformat(row["next_run"]) if row["next_run"] else None,
                    status=row["status"],
                    priority=row["priority"],
                    total_runs=row["total_runs"],
                    success_runs=row["success_runs"],
                    failed_runs=row["failed_runs"],
                    last_items_count=row["last_items_count"],
                )
            return None

    def get_active_tasks(self) -> List[CrawlingTask]:
        """获取所有活跃任务"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM crawling_tasks WHERE status = 'active' ORDER BY priority")
            rows = cursor.fetchall()
            tasks = []
            for row in rows:
                tasks.append(CrawlingTask(
                    id=row["id"],
                    platform=Platform(row["platform"]),
                    task_type=row["task_type"],
                    params=json.loads(row["params"]) if row["params"] else {},
                    schedule=row["schedule"],
                    last_run=datetime.fromisoformat(row["last_run"]) if row["last_run"] else None,
                    next_run=datetime.fromisoformat(row["next_run"]) if row["next_run"] else None,
                    status=row["status"],
                    priority=row["priority"],
                    total_runs=row["total_runs"],
                    success_runs=row["success_runs"],
                    failed_runs=row["failed_runs"],
                    last_items_count=row["last_items_count"],
                ))
            return tasks

    # ========== 日志操作 ==========

    def save_log(self, log: CrawlingLog) -> bool:
        """保存日志"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO crawling_logs (
                    id, task_id, started_at, finished_at, status,
                    items_found, items_saved, items_duplicated, items_filtered,
                    error_message, error_stack, duration_seconds
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                log.id,
                log.task_id,
                log.started_at.isoformat(),
                log.finished_at.isoformat() if log.finished_at else None,
                log.status,
                log.items_found,
                log.items_saved,
                log.items_duplicated,
                log.items_filtered,
                log.error_message,
                log.error_stack,
                log.duration_seconds,
            ))
            conn.commit()
            return True

    def get_recent_logs(self, task_id: Optional[str] = None, limit: int = 20) -> List[CrawlingLog]:
        """获取最近的日志"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if task_id:
                cursor.execute(
                    "SELECT * FROM crawling_logs WHERE task_id = ? ORDER BY started_at DESC LIMIT ?",
                    (task_id, limit)
                )
            else:
                cursor.execute(
                    "SELECT * FROM crawling_logs ORDER BY started_at DESC LIMIT ?",
                    (limit,)
                )
            rows = cursor.fetchall()
            logs = []
            for row in rows:
                logs.append(CrawlingLog(
                    id=row["id"],
                    task_id=row["task_id"],
                    started_at=datetime.fromisoformat(row["started_at"]),
                    finished_at=datetime.fromisoformat(row["finished_at"]) if row["finished_at"] else None,
                    status=row["status"],
                    items_found=row["items_found"],
                    items_saved=row["items_saved"],
                    items_duplicated=row["items_duplicated"],
                    items_filtered=row["items_filtered"],
                    error_message=row["error_message"],
                    error_stack=row["error_stack"],
                    duration_seconds=row["duration_seconds"],
                ))
            return logs

    # ========== 统计操作 ==========

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        # 如果初始化时出错，返回空统计
        if self._db_error:
            return {
                "total_articles": 0,
                "by_platform": {},
                "recent_24h": 0,
                "avg_relevance": 0.0,
                "error": self._db_error,
            }

        with self._get_connection() as conn:
            cursor = conn.cursor()

            # 总文章数
            cursor.execute("SELECT COUNT(*) FROM articles")
            total_articles = cursor.fetchone()[0]

            # 按平台统计
            cursor.execute("SELECT platform, COUNT(*) FROM articles GROUP BY platform")
            by_platform = {row[0]: row[1] for row in cursor.fetchall()}

            # 最近24小时
            cursor.execute("""
                SELECT COUNT(*) FROM articles
                WHERE crawled_at >= datetime('now', '-24 hours')
            """)
            recent_24h = cursor.fetchone()[0]

            # 平均相关性
            cursor.execute("SELECT AVG(relevance_score) FROM articles WHERE relevance_score > 0")
            avg_relevance = cursor.fetchone()[0] or 0.0

            return {
                "total_articles": total_articles,
                "by_platform": by_platform,
                "recent_24h": recent_24h,
                "avg_relevance": round(avg_relevance, 3),
            }
