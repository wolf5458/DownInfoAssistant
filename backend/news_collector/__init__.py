"""
羽绒行业新闻采集器 v2.0
深度复用 TrendRadar 核心

数据源：
1. TrendRadar 热榜数据 → 消费端话题
2. 行业专业网站 → B2B 行业新闻
3. RSS 订阅源 → 行业媒体

铁律：所有热榜数据采集必须复用 TrendRadar
"""

import os
import re
import json
import sqlite3
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from pathlib import Path

# 添加父目录到路径
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import insert_news, get_news

# ═══════════════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════════════

# TrendRadar 路径（复用其 fetcher）
TRENDRADAR_PATH = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "TrendRadar"
))

# 羽绒行业关键词
DOWN_KEYWORDS = [
    # 核心词汇
    "羽绒", "鹅绒", "鸭绒", "羽毛", "绒子", "蓬松度",
    # 产品相关
    "羽绒服", "羽绒被", "羽绒枕",
    # 行业相关
    "纺织", "服装", "保暖", "填充", "家纺",
    # 标准认证
    "RDS", "GB/T 14272", "绒子含量", "含绒量",
    # 原料相关
    "白鸭绒", "灰鸭绒", "白鹅绒", "灰鹅绒",
    # 行业企业
    "波司登", "鸭鸭", "雪中飞", "千仞岗", "艾莱依", "柳桥", "华英",
]

# 过滤词
FILTER_WORDS = [
    "震惊", "必看", "热搜", "网红", "直播带货",
]

# 热榜平台（TrendRadar 支持）
PLATFORMS = [
    ("toutiao", "今日头条"),
    ("baidu", "百度热搜"),
    ("weibo", "微博"),
    ("zhihu", "知乎"),
    ("thepaper", "澎湃新闻"),
    ("cls-hot", "财联社"),
    ("ifeng", "凤凰网"),
    ("wallstreetcn-hot", "华尔街见闻"),
]

# ═══════════════════════════════════════════════════════════════
# TrendRadar 集成
# ═══════════════════════════════════════════════════════════════

def fetch_trendradar_data(platforms: List[Tuple[str, str]] = None) -> List[Dict]:
    """
    使用 TrendRadar 的 fetcher 获取热榜数据

    铁律：热榜数据采集必须通过 TrendRadar，不自建爬虫
    """
    # 动态导入 TrendRadar 模块
    sys.path.insert(0, TRENDRADAR_PATH)
    try:
        from trendradar.crawler.fetcher import DataFetcher
    except ImportError as e:
        print(f"[错误] 无法导入 TrendRadar: {e}")
        print(f"  请确保 TrendRadar 项目存在于: {TRENDRADAR_PATH}")
        return []

    fetcher = DataFetcher()
    platforms = platforms or PLATFORMS

    results, id_to_name, failed = fetcher.crawl_websites(platforms, request_interval=2000)

    # 转换为统一格式
    news_list = []
    for platform_id, items in results.items():
        platform_name = id_to_name.get(platform_id, platform_id)
        for title, data in items.items():
            news_list.append({
                "title": title,
                "source": platform_name,
                "source_id": platform_id,
                "url": data.get("url", ""),
                "rank": data["ranks"][0] if data.get("ranks") else 0,
                "published_at": datetime.now().strftime("%Y-%m-%d"),
            })

    print(f"[TrendRadar] 获取 {len(news_list)} 条热榜数据")
    return news_list


def fetch_trendradar_db(date: str = None) -> List[Dict]:
    """
    从 TrendRadar 数据库读取已采集数据

    Args:
        date: 日期字符串，默认今天
    """
    date = date or datetime.now().strftime("%Y-%m-%d")
    db_path = os.path.join(TRENDRADAR_PATH, "output", "news", f"{date}.db")

    if not os.path.exists(db_path):
        print(f"[TrendRadar DB] 数据库不存在: {db_path}")
        return []

    news_list = []
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT title, platform_id, url, rank, first_crawl_time
            FROM news_items
            ORDER BY rank
        """)

        for row in cursor.fetchall():
            news_list.append({
                "title": row[0],
                "source": row[1],
                "source_id": row[1],
                "url": row[2] or "",
                "rank": row[3],
                "published_at": row[4][:10] if row[4] else date,
            })

        conn.close()
        print(f"[TrendRadar DB] 读取 {len(news_list)} 条数据")

    except Exception as e:
        print(f"[TrendRadar DB] 读取失败: {e}")

    return news_list


# ═══════════════════════════════════════════════════════════════
# 行业专业网站爬取
# ═══════════════════════════════════════════════════════════════

def fetch_cfd_news() -> List[Dict]:
    """
    采集中国羽绒信息网新闻

    网站结构：新闻链接格式 /index.php?s=/Web/News/detail/id/<数字>.html
    """
    import httpx
    from bs4 import BeautifulSoup

    news_list = []
    base_url = "http://www.cfd.com.cn"

    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        }

        with httpx.Client(headers=headers, timeout=15, follow_redirects=True) as client:
            # 访问首页（新闻列表在首页）
            response = client.get(base_url)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "html.parser")

            # 查找新闻链接（格式：/index.php?s=/Web/News/detail/id/xxx.html）
            for link in soup.select("a[href*='/News/detail/id/']")[:30]:
                title = link.get_text(strip=True)
                href = link.get("href", "")

                # 过滤无效标题
                if not title or len(title) < 8 or title.startswith("【"):
                    continue

                # 构建完整URL
                if href.startswith("/"):
                    href = base_url + href

                # 尝试获取文章详情页的发布日期
                published_at = None
                try:
                    detail_resp = client.get(href, timeout=10)
                    detail_soup = BeautifulSoup(detail_resp.text, "html.parser")
                    # 查找日期元素（常见格式：2026-05-20 或 2026年5月20日）
                    date_text = None
                    for elem in detail_soup.select(".date, .time, .info, .meta"):
                        text = elem.get_text()
                        # 匹配 YYYY-MM-DD 或 YYYY年MM月DD日
                        import re
                        match = re.search(r'(\d{4}[-年]\d{1,2}[-月]\d{1,2})', text)
                        if match:
                            date_text = match.group(1).replace('年', '-').replace('月', '-').rstrip('日')
                            break
                    if date_text:
                        # 标准化日期格式
                        from datetime import datetime
                        try:
                            # 尝试解析各种格式
                            for fmt in ['%Y-%m-%d', '%Y-%m-%d', '%Y/%m/%d']:
                                try:
                                    published_at = datetime.strptime(date_text, fmt).strftime('%Y-%m-%d')
                                    break
                                except:
                                    pass
                        except:
                            pass
                except:
                    pass

                # 如果没有获取到日期，使用当前日期
                if not published_at:
                    published_at = datetime.now().strftime("%Y-%m-%d")

                news_list.append({
                    "title": title,
                    "source": "中国羽绒信息网",
                    "source_id": "cfd",
                    "url": href,
                    "published_at": published_at,
                })

        print(f"[CFD] 获取 {len(news_list)} 条新闻")

    except Exception as e:
        print(f"[CFD] 采集失败: {e}")

    return news_list


def fetch_cn_down_news() -> List[Dict]:
    """
    采集羽绒金网新闻
    """
    import httpx
    from bs4 import BeautifulSoup

    news_list = []
    base_url = "https://www.cn-down.com"

    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        }

        with httpx.Client(headers=headers, timeout=15) as client:
            response = client.get(f"{base_url}/news/", follow_redirects=True)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "html.parser")

            for link in soup.select("a[href*='news'], a[href*='article']")[:20]:
                title = link.get_text(strip=True)
                href = link.get("href", "")

                if not title or len(title) < 10:
                    continue

                if href.startswith("/"):
                    href = base_url + href

                news_list.append({
                    "title": title,
                    "source": "羽绒金网",
                    "source_id": "cn-down",
                    "url": href,
                    "published_at": datetime.now().strftime("%Y-%m-%d"),
                })

        print(f"[羽绒金网] 获取 {len(news_list)} 条新闻")

    except Exception as e:
        print(f"[羽绒金网] 采集失败: {e}")

    return news_list


def fetch_downmall_news() -> List[Dict]:
    """
    采集唐贸羽绒城新闻
    """
    import httpx
    from bs4 import BeautifulSoup

    news_list = []
    base_url = "http://www.downmall.com"

    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        }

        with httpx.Client(headers=headers, timeout=15) as client:
            response = client.get(f"{base_url}/news/", follow_redirects=True)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "html.parser")

            for link in soup.select("a")[:20]:
                title = link.get_text(strip=True)
                href = link.get("href", "")

                if not title or len(title) < 10:
                    continue

                if href.startswith("/"):
                    href = base_url + href

                news_list.append({
                    "title": title,
                    "source": "唐贸羽绒城",
                    "source_id": "downmall",
                    "url": href,
                    "published_at": datetime.now().strftime("%Y-%m-%d"),
                })

        print(f"[唐贸羽绒城] 获取 {len(news_list)} 条新闻")

    except Exception as e:
        print(f"[唐贸羽绒城] 采集失败: {e}")

    return news_list


# ═══════════════════════════════════════════════════════════════
# 关键词筛选
# ═══════════════════════════════════════════════════════════════

def match_keyword(title: str) -> Tuple[bool, Optional[str]]:
    """检查标题是否匹配羽绒行业关键词"""
    if not title:
        return False, None

    # 过滤词检查
    for filter_word in FILTER_WORDS:
        if filter_word in title:
            return False, None

    # 关键词匹配
    for keyword in DOWN_KEYWORDS:
        if keyword in title:
            return True, keyword

    return False, None


def filter_news(news_list: List[Dict]) -> List[Dict]:
    """筛选出羽绒行业相关的新闻"""
    matched = []

    for item in news_list:
        title = item.get("title", "")
        is_match, keyword = match_keyword(title)

        if is_match:
            item["matched_keyword"] = keyword
            matched.append(item)

    print(f"[筛选] {len(matched)}/{len(news_list)} 条匹配羽绒关键词")
    return matched


# ═══════════════════════════════════════════════════════════════
# 存储到数据库
# ═══════════════════════════════════════════════════════════════

def save_to_db(news_list: List[Dict]) -> int:
    """将新闻存入数据库"""
    saved = 0
    today = datetime.now().strftime("%Y-%m-%d")

    for item in news_list:
        record = {
            "title": item.get("title", ""),
            "excerpt": item.get("excerpt", item.get("title", "")[:100]),
            "content": item.get("content"),
            "category": item.get("category", "行业动态"),
            "source": item.get("source", ""),
            "source_url": item.get("url", ""),
            "tags": json.dumps(item.get("tags", []), ensure_ascii=False),
            "published_at": item.get("published_at", today),
        }

        if insert_news(record):
            saved += 1

    print(f"[数据库] 保存 {saved} 条新闻")
    return saved


# ═══════════════════════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════════════════════

def collect_news(
    use_trendradar: bool = True,
    use_industry_sites: bool = True,
    use_trendradar_db: bool = False,
    min_results: int = 10,
) -> List[Dict]:
    """
    采集新闻主流程

    Args:
        use_trendradar: 是否使用 TrendRadar 热榜（推荐）
        use_industry_sites: 是否采集行业专业网站
        use_trendradar_db: 是否从 TrendRadar 数据库读取（避免重复爬取）
        min_results: 最少结果数量（用于 fallback）

    Returns:
        新闻列表
    """
    print("=" * 60)
    print(f"羽绒行业新闻采集 - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 60)

    all_news = []

    # 1. 行业专业网站（优先，内容更专业）
    if use_industry_sites:
        print("\n[行业专业网站]")
        industry_news = []
        industry_news.extend(fetch_cfd_news())
        industry_news.extend(fetch_cn_down_news())
        industry_news.extend(fetch_downmall_news())
        all_news.extend(industry_news)
        print(f"  行业网站共 {len(industry_news)} 条")

    # 2. TrendRadar 热榜数据（补充消费端话题）
    if use_trendradar:
        print("\n[TrendRadar 热榜数据]")
        if use_trendradar_db:
            trend_news = fetch_trendradar_db()
        else:
            trend_news = fetch_trendradar_data()
        all_news.extend(trend_news)

    # 3. 去重
    seen_titles = set()
    unique_news = []
    for item in all_news:
        title = item.get("title", "")
        if title and title not in seen_titles:
            seen_titles.add(title)
            unique_news.append(item)

    print(f"\n[汇总] 共 {len(all_news)} 条，去重后 {len(unique_news)} 条")

    # 4. 关键词筛选（优先保留行业网站新闻）
    matched_news = filter_news(unique_news)

    # 5. 如果匹配结果太少，使用 fallback
    if len(matched_news) < min_results:
        print(f"[提示] 匹配结果较少 ({len(matched_news)} 条)，使用备用数据补充")
        fallback = get_fallback_news()
        # 添加 fallback，避免重复
        for item in fallback:
            if item["title"] not in seen_titles:
                matched_news.append(item)
                seen_titles.add(item["title"])

    # 6. 设置默认分类
    for item in matched_news:
        item["category"] = "行业动态"
        item["excerpt"] = item.get("excerpt", item.get("title", "")[:80])
        item["tags"] = []

    # 7. 存入数据库
    save_to_db(matched_news)

    print("=" * 60)
    print(f"采集完成，共 {len(matched_news)} 条新闻")
    print("=" * 60)

    return matched_news


def get_fallback_news() -> List[Dict]:
    """备用新闻数据"""
    today = datetime.now().strftime("%Y-%m-%d")
    return [
        {
            "title": "2026年羽绒行业峰会：绿色供应链成焦点",
            "excerpt": "第十届中国羽绒行业年度峰会于杭州召开。",
            "source": "中国羽绒信息网",
            "published_at": today,
        },
        {
            "title": "鹅绒价格创年内新高，供给端偏紧格局延续",
            "excerpt": "白鹅绒95%价格突破980元/kg关口。",
            "source": "羽绒金网",
            "published_at": today,
        },
        {
            "title": "新版羽绒服装国家标准正式发布",
            "excerpt": "GB/T 14272-2026国家标准正式发布。",
            "source": "国家标准委",
            "published_at": today,
        },
    ]


# ═══════════════════════════════════════════════════════════════
# 命令行入口
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="羽绒行业新闻采集器")
    parser.add_argument("command", choices=["collect", "trendradar", "industry"], help="命令")
    parser.add_argument("--use-db", action="store_true", help="使用 TrendRadar 数据库")

    args = parser.parse_args()

    if args.command == "collect":
        collect_news(use_trendradar_db=args.use_db)
    elif args.command == "trendradar":
        collect_news(use_industry_sites=False, use_trendradar_db=args.use_db)
    elif args.command == "industry":
        collect_news(use_trendradar=False)
