"""
微博热搜适配器

获取微博实时热搜榜数据。
使用公开API，无需登录。
"""

import asyncio
import json
import urllib.request
from datetime import datetime
from typing import AsyncIterator, List, Optional, Dict, Any

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


class WeiboHotAdapter(BaseAdapter):
    """
    微博热搜适配器

    使用公开API获取微博热搜榜数据。
    无需登录，实时性高。
    """

    platform = Platform.WEIBO

    # 微博热搜API
    HOT_SEARCH_API = "https://weibo.com/ajax/side/hotSearch"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://weibo.com",
        }

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        """
        执行爬取任务

        Args:
            task: 任务配置

        Yields:
            Article: 爬取到的文章
        """
        limit = task.params.get("limit", 50)
        articles = await self.get_hot_search(limit)
        for article in articles:
            yield article

    async def get_hot_search(self, limit: int = 50) -> List[Article]:
        """
        获取微博热搜榜

        Args:
            limit: 返回数量

        Returns:
            文章列表
        """
        try:
            # 尝试使用公开API
            data = await self._fetch_hot_search_api()

            if not data:
                # 如果API失败，使用备用方案
                data = await self._fetch_hot_search_backup()

            articles = []
            for i, item in enumerate(data[:limit]):
                article = self._parse_hot_item(item, i + 1)
                if article:
                    articles.append(article)

            print(f"[WeiboHot] 获取热搜 {len(articles)} 条")
            return articles

        except Exception as e:
            print(f"[WeiboHot] 获取热搜失败: {e}")
            return []

    async def _fetch_hot_search_api(self) -> List[Dict]:
        """使用微博API获取热搜"""
        try:
            url = "https://weibo.com/ajax/side/hotSearch"
            req = urllib.request.Request(url, headers=self.headers, method="GET")

            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            if data.get("ok") == 1:
                return data.get("data", {}).get("realtime", [])
            return []

        except Exception as e:
            print(f"[WeiboHot] API请求失败: {e}")
            return []

    async def _fetch_hot_search_backup(self) -> List[Dict]:
        """备用方案：使用第三方热搜API"""
        try:
            # 使用公开的热搜聚合API
            url = "https://api.vvhan.com/api/weibo/hot"
            req = urllib.request.Request(url, headers={"User-Agent": self.headers["User-Agent"]})

            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            if data.get("success"):
                return data.get("data", [])
            return []

        except Exception as e:
            print(f"[WeiboHot] 备用API失败: {e}")
            return []

    def _parse_hot_item(self, item: Dict, rank: int) -> Optional[Article]:
        """
        解析热搜条目

        Args:
            item: 原始数据
            rank: 排名

        Returns:
            Article对象
        """
        try:
            # 兼容两种API格式
            word = item.get("word") or item.get("title", "")
            if not word:
                return None

            # 热度
            hot_count = item.get("raw_hot") or item.get("hot", 0)
            if isinstance(hot_count, str):
                hot_count = int(hot_count.replace(",", ""))

            # 标签（新、热、沸等）
            label = item.get("icon_desc") or item.get("label", "")

            # URL
            url = item.get("url", "")
            if not url:
                url = f"https://s.weibo.com/weibo?q={word}"

            # 构建内容
            content = f"微博热搜第{rank}名：{word}"
            if hot_count:
                content += f"\n热度：{self._format_number(hot_count)}"
            if label:
                content += f"\n标签：{label}"

            # 生成ID
            import hashlib
            source_id = hashlib.md5(word.encode()).hexdigest()[:12]

            return self._create_article(
                source_id=f"hot_{source_id}",
                source_url=url,
                title=f"【微博热搜{rank}】{word}",
                content=content,
                published_at=datetime.now(),
                content_type=ContentType.POST,
                view_count=hot_count,
            )

        except Exception as e:
            print(f"[WeiboHot] 解析条目失败: {e}")
            return None

    @staticmethod
    def _format_number(num: int) -> str:
        """格式化数字"""
        if num >= 100000000:
            return f"{num/100000000:.1f}亿"
        elif num >= 10000:
            return f"{num/10000:.1f}万"
        return str(num)
