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
from datetime import datetime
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
    {"name": "羽绒金网", "url": "http://www.yrjw.com", "category": "价格行情"},
    {"name": "中国羽绒信息网", "url": "http://www.cfd.com.cn", "category": "价格行情"},
    {"name": "唐贸羽绒城", "url": "http://www.downmall.com", "category": "价格行情"},
    {"name": "中国羽绒工业协会", "url": "http://www.cndown.org", "category": "行业协会"},
    {"name": "纺织服装周刊", "url": "http://www.texweekly.com", "category": "行业媒体"},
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
        conn.commit()


def add_source(source: Dict) -> bool:
    """添加信息源"""
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR IGNORE INTO news_sources
                (name, url, category, quality_score, relevance_score, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                source.get("name", ""),
                source.get("url", ""),
                source.get("category", "其他"),
                source.get("quality_score", 0),
                source.get("relevance_score", 0),
                source.get("status", "pending"),
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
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
    for seed in SEED_SOURCES:
        add_source({**seed, "status": "active", "quality_score": 80})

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


# ═══════════════════════════════════════════════════════════════
# 测试
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="信息源发现工具")
    parser.add_argument("--run", action="store_true", help="运行信息源发现")
    parser.add_argument("--list", action="store_true", help="列出所有信息源")
    parser.add_argument("--pending", action="store_true", help="列出待审核信息源")

    args = parser.parse_args()

    init_source_table()

    if args.run:
        run_discovery()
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
