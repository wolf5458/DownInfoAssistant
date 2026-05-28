"""
自进化信源库管理模块

实现信源的：
- 自我发现：从现有内容中发现新信源
- 自我评估：基于质量指标评估信源价值
- 自我管理：自动新增优质信源、淘汰劣质信源
- 自我学习：持续优化采集策略

核心思想：
- 信源是动态的，不是静态配置
- 让数据驱动信源库的演化
- 人机协同：AI推荐 + 人工确认
"""

import json
import sqlite3
import hashlib
import re
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path


class SourceStatus(str, Enum):
    """信源状态"""
    ACTIVE = "active"           # 活跃使用中
    PROBATION = "probation"     # 试用观察期
    DISABLED = "disabled"       # 已禁用
    BLACKLISTED = "blacklisted" # 黑名单


class SourceType(str, Enum):
    """信源类型"""
    INDUSTRY_SITE = "industry_site"   # 行业网站
    NEWS_PORTAL = "news_portal"       # 新闻门户
    SOCIAL_MEDIA = "social_media"     # 社交媒体
    GOVERNMENT = "government"         # 政府机构
    RESEARCH = "research"             # 研究机构
    UNKNOWN = "unknown"               # 待分类


@dataclass
class Source:
    """信源实体"""
    id: str                              # 唯一标识（域名hash）
    domain: str                          # 域名
    name: str                            # 名称
    url: str                             # 主页URL
    source_type: SourceType              # 类型
    status: SourceStatus = SourceStatus.PROBATION

    # 采集配置
    crawl_urls: List[str] = field(default_factory=list)    # 采集URL列表
    crawl_frequency: int = 60             # 采集频率（分钟）
    last_crawled: Optional[str] = None    # 最后采集时间

    # 质量指标
    total_articles: int = 0               # 总采集文章数
    high_quality_articles: int = 0        # 高质量文章数（score>=0.5）
    avg_relevance_score: float = 0.0      # 平均相关性分数
    last_error: Optional[str] = None      # 最后错误信息
    consecutive_errors: int = 0           # 连续错误次数

    # 发现来源
    discovered_from: Optional[str] = None  # 从哪个信源发现的
    discovered_at: Optional[str] = None    # 发现时间

    # 元数据
    tags: List[str] = field(default_factory=list)
    notes: str = ""
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def compute_quality_score(self) -> float:
        """计算信源质量分数 (0-100)"""
        if self.total_articles == 0:
            return 0.0

        # 1. 高质量文章比例 (40分)
        quality_ratio = self.high_quality_articles / self.total_articles
        quality_score = quality_ratio * 40

        # 2. 平均相关性分数 (30分)
        relevance_score = self.avg_relevance_score * 30

        # 3. 稳定性 (20分) - 连续错误扣分
        stability_score = max(0, 20 - self.consecutive_errors * 5)

        # 4. 活跃度 (10分) - 最近有采集
        if self.last_crawled:
            last_dt = datetime.fromisoformat(self.last_crawled)
            hours_ago = (datetime.now() - last_dt).total_seconds() / 3600
            activity_score = max(0, 10 - hours_ago / 24)
        else:
            activity_score = 0

        return round(quality_score + relevance_score + stability_score + activity_score, 1)

    def should_promote(self) -> bool:
        """是否应该升级为正式信源"""
        return (
            self.status == SourceStatus.PROBATION and
            self.total_articles >= 10 and
            self.compute_quality_score() >= 50
        )

    def should_disable(self) -> bool:
        """是否应该禁用"""
        return (
            self.consecutive_errors >= 5 or
            (self.total_articles >= 20 and self.compute_quality_score() < 30)
        )

    def should_blacklist(self) -> bool:
        """是否应该加入黑名单"""
        return (
            self.consecutive_errors >= 10 or
            (self.total_articles >= 50 and self.high_quality_articles == 0)
        )


class SourceRegistry:
    """
    信源注册表

    管理所有信源的生命周期。
    """

    # 已知的优质信源（种子信源）
    SEED_SOURCES = [
        {
            "domain": "cn-down.com",
            "name": "羽绒金网",
            "url": "https://www.cn-down.com",
            "source_type": SourceType.INDUSTRY_SITE,
            "crawl_urls": [
                "https://www.cn-down.com/market",
                "https://www.cn-down.com/news",
            ],
            "tags": ["price", "news", "official"],
            "status": SourceStatus.ACTIVE,
        },
        {
            "domain": "cfd.com.cn",
            "name": "中国羽绒信息网",
            "url": "https://www.cfd.com.cn",
            "source_type": SourceType.INDUSTRY_SITE,
            "crawl_urls": ["https://www.cfd.com.cn"],
            "tags": ["news", "policy", "official"],
            "status": SourceStatus.ACTIVE,
        },
        {
            "domain": "downmall.com",
            "name": "唐贸羽绒城",
            "url": "https://www.downmall.com",
            "source_type": SourceType.INDUSTRY_SITE,
            "crawl_urls": ["https://www.downmall.com"],
            "tags": ["market", "trade"],
            "status": SourceStatus.PROBATION,
        },
    ]

    # 行业关键词（用于识别相关网站）
    INDUSTRY_KEYWORDS = [
        "羽绒", "鹅绒", "鸭绒", "羽毛", "down", "feather",
        "羽绒服", "羽绒被", "保暖", "fill power",
        "波司登", "鸭鸭", "雪中飞", "千仞岗",
    ]

    def __init__(self, db_path: str = "data/collector.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """初始化数据库"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        # 信源表
        c.execute("""
            CREATE TABLE IF NOT EXISTS sources (
                id TEXT PRIMARY KEY,
                domain TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                url TEXT NOT NULL,
                source_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'probation',

                crawl_urls TEXT DEFAULT '[]',
                crawl_frequency INTEGER DEFAULT 60,
                last_crawled TEXT,

                total_articles INTEGER DEFAULT 0,
                high_quality_articles INTEGER DEFAULT 0,
                avg_relevance_score REAL DEFAULT 0,
                last_error TEXT,
                consecutive_errors INTEGER DEFAULT 0,

                discovered_from TEXT,
                discovered_at TEXT,

                tags TEXT DEFAULT '[]',
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        # 信源发现日志
        c.execute("""
            CREATE TABLE IF NOT EXISTS source_discoveries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                discovered_url TEXT NOT NULL,
                context TEXT,
                discovered_at TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                FOREIGN KEY (source_id) REFERENCES sources(id)
            )
        """)

        conn.commit()
        conn.close()

        # 初始化种子信源
        self._init_seed_sources()

    def _init_seed_sources(self):
        """初始化种子信源"""
        for seed in self.SEED_SOURCES:
            try:
                self.add_source(Source(
                    id=self._domain_to_id(seed["domain"]),
                    domain=seed["domain"],
                    name=seed["name"],
                    url=seed["url"],
                    source_type=seed["source_type"],
                    status=seed.get("status", SourceStatus.ACTIVE),
                    crawl_urls=seed.get("crawl_urls", []),
                    tags=seed.get("tags", []),
                ))
            except sqlite3.IntegrityError:
                pass  # 已存在

    def _domain_to_id(self, domain: str) -> str:
        """域名转ID"""
        return hashlib.md5(domain.encode()).hexdigest()[:12]

    def add_source(self, source: Source) -> bool:
        """添加信源"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        try:
            c.execute("""
                INSERT INTO sources (
                    id, domain, name, url, source_type, status,
                    crawl_urls, crawl_frequency, last_crawled,
                    total_articles, high_quality_articles, avg_relevance_score,
                    last_error, consecutive_errors,
                    discovered_from, discovered_at,
                    tags, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                source.id, source.domain, source.name, source.url,
                source.source_type.value, source.status.value,
                json.dumps(source.crawl_urls), source.crawl_frequency, source.last_crawled,
                source.total_articles, source.high_quality_articles, source.avg_relevance_score,
                source.last_error, source.consecutive_errors,
                source.discovered_from, source.discovered_at,
                json.dumps(source.tags), source.notes,
                source.created_at, source.updated_at
            ))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
        finally:
            conn.close()

    def get_source(self, source_id: str) -> Optional[Source]:
        """获取信源"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        c.execute("SELECT * FROM sources WHERE id = ?", (source_id,))
        row = c.fetchone()
        conn.close()

        if row:
            return self._row_to_source(row)
        return None

    def get_source_by_domain(self, domain: str) -> Optional[Source]:
        """通过域名获取信源"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        c.execute("SELECT * FROM sources WHERE domain = ?", (domain,))
        row = c.fetchone()
        conn.close()

        if row:
            return self._row_to_source(row)
        return None

    def get_active_sources(self) -> List[Source]:
        """获取所有活跃信源"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        c.execute("""
            SELECT * FROM sources
            WHERE status IN ('active', 'probation')
            ORDER BY avg_relevance_score DESC
        """)
        rows = c.fetchall()
        conn.close()

        return [self._row_to_source(row) for row in rows]

    def _row_to_source(self, row: tuple) -> Source:
        """数据库行转Source对象"""
        return Source(
            id=row[0],
            domain=row[1],
            name=row[2],
            url=row[3],
            source_type=SourceType(row[4]),
            status=SourceStatus(row[5]),
            crawl_urls=json.loads(row[6]) if row[6] else [],
            crawl_frequency=row[7],
            last_crawled=row[8],
            total_articles=row[9],
            high_quality_articles=row[10],
            avg_relevance_score=row[11],
            last_error=row[12],
            consecutive_errors=row[13],
            discovered_from=row[14],
            discovered_at=row[15],
            tags=json.loads(row[16]) if row[16] else [],
            notes=row[17] or "",
            created_at=row[18],
            updated_at=row[19],
        )

    def update_source_stats(
        self,
        domain: str,
        articles_collected: int = 0,
        high_quality: int = 0,
        avg_score: float = 0,
        error: Optional[str] = None,
    ):
        """更新信源统计"""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        now = datetime.now().isoformat()

        if error:
            c.execute("""
                UPDATE sources SET
                    total_articles = total_articles + ?,
                    last_crawled = ?,
                    last_error = ?,
                    consecutive_errors = consecutive_errors + 1,
                    updated_at = ?
                WHERE domain = ?
            """, (articles_collected, now, error, now, domain))
        else:
            # 重新计算平均分
            c.execute("""
                UPDATE sources SET
                    total_articles = total_articles + ?,
                    high_quality_articles = high_quality_articles + ?,
                    avg_relevance_score = (avg_relevance_score * total_articles + ? * ?) / (total_articles + ?),
                    last_crawled = ?,
                    consecutive_errors = 0,
                    updated_at = ?
                WHERE domain = ?
            """, (articles_collected, high_quality, avg_score, articles_collected,
                  articles_collected, now, now, domain))

        conn.commit()
        conn.close()

    def promote_source(self, domain: str) -> bool:
        """升级信源为正式"""
        source = self.get_source_by_domain(domain)
        if source and source.should_promote():
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            c.execute("""
                UPDATE sources SET status = 'active', updated_at = ?
                WHERE domain = ?
            """, (datetime.now().isoformat(), domain))
            conn.commit()
            conn.close()
            return True
        return False

    def disable_source(self, domain: str, reason: str = "") -> bool:
        """禁用信源"""
        source = self.get_source_by_domain(domain)
        if source and source.should_disable():
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            c.execute("""
                UPDATE sources SET status = 'disabled', notes = ?, updated_at = ?
                WHERE domain = ?
            """, (reason, datetime.now().isoformat(), domain))
            conn.commit()
            conn.close()
            return True
        return False

    def blacklist_source(self, domain: str, reason: str = "") -> bool:
        """加入黑名单"""
        source = self.get_source_by_domain(domain)
        if source and source.should_blacklist():
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            c.execute("""
                UPDATE sources SET status = 'blacklisted', notes = ?, updated_at = ?
                WHERE domain = ?
            """, (reason, datetime.now().isoformat(), domain))
            conn.commit()
            conn.close()
            return True
        return False


class SourceDiscovery:
    """
    信源发现引擎

    从采集的内容中自动发现新信源。
    """

    # URL提取正则
    URL_PATTERN = re.compile(
        r'https?://(?:www\.)?([a-zA-Z0-9][-a-zA-Z0-9]*\.)+[a-zA-Z]{2,}(?:/[^\s<>"\']*)?'
    )

    # 排除域名（非行业相关）
    EXCLUDED_DOMAINS = {
        'google.com', 'baidu.com', 'bing.com', 'yahoo.com',
        'facebook.com', 'twitter.com', 'weibo.com', 'zhihu.com',
        'taobao.com', 'jd.com', 'tmall.com', 'amazon.com',
        'youtube.com', 'bilibili.com', 'youku.com',
        'linkedin.com', 'github.com', 'gitlab.com',
    }

    def __init__(self, registry: SourceRegistry):
        self.registry = registry

    def extract_urls_from_content(self, content: str) -> List[str]:
        """从内容中提取URL"""
        urls = self.URL_PATTERN.findall(content)
        return list(set(urls))

    def extract_urls_from_html(self, html: str, base_domain: str) -> List[Tuple[str, str]]:
        """从HTML中提取外部链接"""
        # 提取链接和锚文本
        link_pattern = re.compile(
            r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>([^<]+)</a>',
            re.IGNORECASE
        )

        links = []
        for match in link_pattern.finditer(html):
            url, anchor = match.groups()
            anchor = anchor.strip()

            # 过滤
            if not url.startswith('http'):
                continue
            if base_domain in url:
                continue  # 内部链接

            # 提取域名
            domain_match = re.search(r'://(?:www\.)?([^/]+)', url)
            if domain_match:
                domain = domain_match.group(1)
                if domain not in self.EXCLUDED_DOMAINS:
                    links.append((url, anchor))

        return links

    def evaluate_url_relevance(self, url: str, anchor_text: str, context: str) -> float:
        """评估URL与行业的相关性"""
        score = 0.0

        # 1. 锚文本包含行业关键词
        for kw in self.registry.INDUSTRY_KEYWORDS:
            if kw.lower() in anchor_text.lower():
                score += 0.2

        # 2. URL包含行业关键词
        for kw in self.registry.INDUSTRY_KEYWORDS:
            if kw.lower() in url.lower():
                score += 0.1

        # 3. 上下文相关性
        if context:
            for kw in self.registry.INDUSTRY_KEYWORDS:
                if kw in context:
                    score += 0.1

        return min(score, 1.0)

    def discover_from_article(
        self,
        article_id: str,
        article_content: str,
        source_domain: str,
    ) -> List[Dict[str, Any]]:
        """从文章中发现潜在信源"""
        discoveries = []

        # 提取URL
        urls = self.extract_urls_from_content(article_content)

        for url in urls:
            # 提取域名
            domain_match = re.search(r'://(?:www\.)?([^/]+)', url)
            if not domain_match:
                continue

            domain = domain_match.group(1)

            # 跳过已存在的
            if self.registry.get_source_by_domain(domain):
                continue

            # 跳过排除的
            if domain in self.EXCLUDED_DOMAINS:
                continue

            # 评估相关性
            relevance = self.evaluate_url_relevance(url, "", article_content)

            if relevance >= 0.3:  # 阈值
                discoveries.append({
                    "domain": domain,
                    "url": url,
                    "relevance": relevance,
                    "discovered_from": source_domain,
                    "context": article_content[:200],
                })

        return discoveries

    def process_discoveries(self, discoveries: List[Dict]) -> List[Source]:
        """处理发现的潜在信源"""
        new_sources = []

        for d in discoveries:
            domain = d["domain"]

            # 创建试用信源
            source = Source(
                id=self.registry._domain_to_id(domain),
                domain=domain,
                name=domain,  # 初始用域名作为名称
                url=d["url"],
                source_type=SourceType.UNKNOWN,
                status=SourceStatus.PROBATION,
                discovered_from=d["discovered_from"],
                discovered_at=datetime.now().isoformat(),
                notes=f"自动发现，相关性: {d['relevance']:.2f}",
            )

            if self.registry.add_source(source):
                new_sources.append(source)
                print(f"[发现] 新信源: {domain} (相关性: {d['relevance']:.2f})")

        return new_sources


class SourceEvolution:
    """
    信源进化引擎

    定期评估和调整信源状态。
    """

    def __init__(self, registry: SourceRegistry):
        self.registry = registry

    def evolve(self) -> Dict[str, List[str]]:
        """
        执行信源进化

        Returns:
            {"promoted": [...], "disabled": [...], "blacklisted": [...]}
        """
        result = {
            "promoted": [],
            "disabled": [],
            "blacklisted": [],
        }

        conn = sqlite3.connect(self.registry.db_path)
        c = conn.cursor()

        # 获取所有试用和活跃信源
        c.execute("""
            SELECT domain, name, status, total_articles,
                   high_quality_articles, avg_relevance_score, consecutive_errors
            FROM sources
            WHERE status IN ('active', 'probation')
        """)

        rows = c.fetchall()
        conn.close()

        for row in rows:
            domain, name, status, total, hq, avg_score, errors = row

            # 构建临时Source对象计算
            temp_source = Source(
                id="",
                domain=domain,
                name=name,
                url="",
                source_type=SourceType.UNKNOWN,
                status=SourceStatus(status),
                total_articles=total,
                high_quality_articles=hq,
                avg_relevance_score=avg_score,
                consecutive_errors=errors,
            )

            quality_score = temp_source.compute_quality_score()

            # 判断操作
            if temp_source.should_blacklist():
                if self.registry.blacklist_source(domain, f"质量分数过低: {quality_score}"):
                    result["blacklisted"].append(f"{name} ({domain})")
                    print(f"[淘汰] 黑名单: {name} (质量: {quality_score})")

            elif temp_source.should_disable():
                if self.registry.disable_source(domain, f"质量分数不足: {quality_score}"):
                    result["disabled"].append(f"{name} ({domain})")
                    print(f"[禁用] 暂停: {name} (质量: {quality_score})")

            elif temp_source.should_promote():
                if self.registry.promote_source(domain):
                    result["promoted"].append(f"{name} ({domain})")
                    print(f"[升级] 正式: {name} (质量: {quality_score})")

        return result

    def get_source_report(self) -> Dict[str, Any]:
        """生成信源报告"""
        conn = sqlite3.connect(self.registry.db_path)
        c = conn.cursor()

        # 按状态统计
        c.execute("""
            SELECT status, COUNT(*), AVG(avg_relevance_score)
            FROM sources
            GROUP BY status
        """)
        status_stats = {row[0]: {"count": row[1], "avg_score": row[2]} for row in c.fetchall()}

        # 质量排名
        c.execute("""
            SELECT domain, name, total_articles, high_quality_articles,
                   avg_relevance_score, consecutive_errors
            FROM sources
            WHERE status = 'active'
            ORDER BY avg_relevance_score DESC
            LIMIT 10
        """)
        top_sources = c.fetchall()

        # 需要关注的信源
        c.execute("""
            SELECT domain, name, total_articles, consecutive_errors, last_error
            FROM sources
            WHERE consecutive_errors > 0
            ORDER BY consecutive_errors DESC
            LIMIT 5
        """)
        warning_sources = c.fetchall()

        conn.close()

        return {
            "status_stats": status_stats,
            "top_sources": [
                {
                    "domain": s[0],
                    "name": s[1],
                    "total": s[2],
                    "hq": s[3],
                    "avg_score": s[4],
                    "errors": s[5],
                }
                for s in top_sources
            ],
            "warning_sources": [
                {
                    "domain": s[0],
                    "name": s[1],
                    "total": s[2],
                    "errors": s[3],
                    "last_error": s[4],
                }
                for s in warning_sources
            ],
        }


# 便捷函数
def get_source_registry() -> SourceRegistry:
    """获取信源注册表"""
    return SourceRegistry()


def get_source_discovery() -> SourceDiscovery:
    """获取信源发现引擎"""
    return SourceDiscovery(get_source_registry())


def get_source_evolution() -> SourceEvolution:
    """获取信源进化引擎"""
    return SourceEvolution(get_source_registry())
