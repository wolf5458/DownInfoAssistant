"""
RSS 订阅适配器

获取行业相关的RSS订阅源数据。
"""

import asyncio
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import AsyncIterator, List, Optional, Dict, Any
from html.parser import HTMLParser

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


class HTMLStripper(HTMLParser):
    """HTML标签清理器"""
    def __init__(self):
        super().__init__()
        self.reset()
        self.fed = []

    def handle_data(self, d):
        self.fed.append(d)

    def get_data(self):
        return ''.join(self.fed)

    @staticmethod
    def strip(html):
        s = HTMLStripper()
        s.feed(html)
        return s.get_data()


class RSSAdapter(BaseAdapter):
    """
    RSS 订阅适配器

    从RSS订阅源获取行业新闻。
    """

    platform = Platform.RSS

    # 预定义的RSS源（纺织、服装、羽绒相关）
    RSS_FEEDS = {
        "textile": [
            # 中国纺织网
            "http://www.texnet.com.cn/rss/news.xml",
            # 纺织服装周刊
            "https://www.taweekly.com/rss.xml",
        ],
        "down": [
            # 如果有羽绒相关的RSS源可以在这里添加
        ],
        "general": [
            # 通用财经/行业新闻
        ]
    }

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/rss+xml, application/xml, text/xml, */*",
        }
        # 可自定义RSS源
        self.custom_feeds = config.get("feeds", []) if config else []

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        """
        执行爬取任务

        Args:
            task: 任务配置，params 可包含 "categories" 和 "feeds"

        Yields:
            Article: 爬取到的文章
        """
        categories = task.params.get("categories", ["textile"])
        feeds = task.params.get("feeds", self.custom_feeds)

        # 收集所有要爬取的RSS源
        all_feeds = list(feeds)
        for cat in categories:
            all_feeds.extend(self.RSS_FEEDS.get(cat, []))

        # 去重
        all_feeds = list(set(all_feeds))

        for feed_url in all_feeds:
            try:
                articles = await self._fetch_feed(feed_url)
                for article in articles:
                    yield article
                await asyncio.sleep(1)  # 避免请求过快
            except Exception as e:
                print(f"[RSS] 获取 {feed_url} 失败: {e}")

    async def _fetch_feed(self, feed_url: str) -> List[Article]:
        """
        获取单个RSS源

        Args:
            feed_url: RSS源URL

        Returns:
            文章列表
        """
        try:
            req = urllib.request.Request(feed_url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                content = resp.read().decode('utf-8', errors='ignore')

            # 解析XML
            root = ET.fromstring(content)

            articles = []
            for item in root.findall('.//item'):
                article = self._parse_item(item, feed_url)
                if article:
                    articles.append(article)

            print(f"[RSS] 获取 {feed_url} -> {len(articles)} 条")
            return articles

        except Exception as e:
            print(f"[RSS] 解析失败 {feed_url}: {e}")
            return []

    def _parse_item(self, item: ET.Element, feed_url: str) -> Optional[Article]:
        """
        解析RSS条目

        Args:
            item: XML元素
            feed_url: 来源RSS URL

        Returns:
            Article对象
        """
        try:
            # 提取字段
            title = item.findtext('title', '')
            link = item.findtext('link', '')
            description = item.findtext('description', '')
            pub_date_str = item.findtext('pubDate', '')

            if not title:
                return None

            # 清理HTML
            content = HTMLStripper.strip(description)

            # 解析日期
            pub_date = self._parse_date(pub_date_str)

            # 生成ID
            import hashlib
            source_id = hashlib.md5(link.encode() if link else title.encode()).hexdigest()[:12]

            return self._create_article(
                source_id=f"rss_{source_id}",
                source_url=link,
                title=title,
                content=content,
                published_at=pub_date,
                content_type=ContentType.ARTICLE,
            )

        except Exception as e:
            print(f"[RSS] 解析条目失败: {e}")
            return None

    @staticmethod
    def _parse_date(date_str: str) -> datetime:
        """解析RSS日期格式"""
        if not date_str:
            return datetime.now()

        # 常见RSS日期格式
        formats = [
            "%a, %d %b %Y %H:%M:%S %z",
            "%a, %d %b %Y %H:%M:%S GMT",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
        ]

        for fmt in formats:
            try:
                return datetime.strptime(date_str.strip(), fmt)
            except:
                continue

        return datetime.now()
