"""
微博关键词搜索适配器

通过微博搜索 API 按关键词采集行业相关内容。
不依赖 Playwright，使用 urllib 直接调用 API。
"""

import asyncio
import json
import re
import urllib.request
import urllib.parse
from datetime import datetime
from typing import List, Optional, Dict, Any, AsyncIterator

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


# 羽绒行业搜索关键词（按优先级排序）
DOWN_INDUSTRY_KEYWORDS = [
    "羽绒行业",
    "羽绒价格",
    "鹅绒行情",
    "鸭绒价格",
    "羽绒服行情",
    "波司登",
    "羽绒采购",
    "白鹅绒",
    "白鸭绒",
    "羽绒出口",
]


class WeiboKeywordAdapter(BaseAdapter):
    """
    微博关键词搜索适配器

    通过微博搜索 API 按关键词采集行业相关内容，
    替代热搜榜采集，确保内容与羽绒行业高度相关。
    """

    platform = Platform.WEIBO

    # 微博搜索 API
    SEARCH_API = "https://weibo.com/ajax/search/searchall"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://weibo.com",
            "X-Requested-With": "XMLHttpRequest",
        }

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        keywords = task.params.get("keywords", DOWN_INDUSTRY_KEYWORDS[:5])
        limit_per_kw = task.params.get("limit_per_keyword", 10)

        for keyword in keywords:
            articles = await self.search_keyword(keyword, limit_per_kw)
            for article in articles:
                yield article

    async def search_keyword(self, keyword: str, limit: int = 10) -> List[Article]:
        """搜索单个关键词"""
        articles = await self._search_via_api(keyword, limit)
        print(f"[WeiboKeyword] 搜索 '{keyword}' -> {len(articles)} 条")
        return articles

    async def search_all_keywords(
        self,
        keywords: Optional[List[str]] = None,
        limit_per_keyword: int = 8,
    ) -> List[Article]:
        """搜索所有行业关键词"""
        keywords = keywords or DOWN_INDUSTRY_KEYWORDS
        all_articles = []
        seen_titles: set = set()

        for i, keyword in enumerate(keywords):
            if i > 0:
                await asyncio.sleep(2.0)
            articles = await self.search_keyword(keyword, limit_per_keyword)
            for article in articles:
                if article.title and article.title not in seen_titles:
                    seen_titles.add(article.title)
                    all_articles.append(article)

        return all_articles

    async def _search_via_api(self, keyword: str, limit: int) -> List[Article]:
        """通过微博搜索 API 获取结果"""
        try:
            params = urllib.parse.urlencode({
                "q": keyword,
                "xsort": "hot",
                "nodup": "1",
                "page": "1",
            })
            url = f"{self.SEARCH_API}?{params}"
            req = urllib.request.Request(url, headers=self.headers)

            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            if data.get("ok") != 1:
                return []

            articles = []
            cards = data.get("data", {}).get("cards", [])

            for card in cards:
                for item in card.get("card_group", []):
                    mblog = item.get("mblog", {})
                    if not mblog:
                        continue

                    article = self._parse_mblog(mblog, keyword)
                    if article:
                        articles.append(article)
                        if len(articles) >= limit:
                            return articles

            return articles

        except Exception as e:
            print(f"[WeiboKeyword] API 搜索失败 '{keyword}': {e}")
            return []

    def _parse_mblog(self, mblog: Dict[str, Any], keyword: str) -> Optional[Article]:
        """解析微博 API 返回的 mblog 对象"""
        try:
            mid = str(mblog.get("mid") or mblog.get("id", ""))
            if not mid:
                return None

            # 内容（去除 HTML 标签）
            text = mblog.get("text", "") or mblog.get("raw_text", "")
            text = re.sub(r'<[^>]+>', '', text).strip()
            text = re.sub(r'\s+', ' ', text)

            if len(text) < 10:
                return None

            title = text[:80] + ("..." if len(text) > 80 else "")

            # 时间
            created_at = mblog.get("created_at", "")
            try:
                published_at = datetime.strptime(created_at, "%a %b %d %H:%M:%S +0800 %Y")
            except Exception:
                published_at = datetime.now()

            # 作者
            user = mblog.get("user", {}) or {}
            author = user.get("screen_name", "")

            # 互动数据
            reposts = mblog.get("reposts_count")
            comments = mblog.get("comments_count")
            likes = mblog.get("attitudes_count")

            uid = user.get("id", "")
            source_url = f"https://weibo.com/{uid}/{mid}" if uid else f"https://weibo.com/detail/{mid}"

            article = self._create_article(
                source_id=mid,
                source_url=source_url,
                title=title,
                content=text,
                published_at=published_at,
                content_type=ContentType.POST,
                author_name=author,
                share_count=reposts,
                comment_count=comments,
                like_count=likes,
            )
            # 关键词搜索结果相关性高
            article.relevance_score = 0.80
            article.keywords = [keyword]
            return article

        except Exception as e:
            print(f"[WeiboKeyword] 解析 mblog 失败: {e}")
            return None
