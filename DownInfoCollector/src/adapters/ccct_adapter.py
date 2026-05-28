"""
中国纺织品进出口商会适配器 (ccct.org.cn)

通过 REST API 采集商会动态、统计分析等栏目。
"""

import asyncio
import re
from datetime import datetime
from typing import List, Optional, Dict, Any, AsyncIterator

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


API_BASE = "https://api.ccct.org.cn"
SITE_URL = "https://www.ccct.org.cn"

CHANNELS = {
    "4361": "商会动态",
    "4117": "统计分析",
}

RELEVANCE_KEYWORDS = [
    "羽绒", "鹅绒", "鸭绒", "羽毛", "绒子",
    "纺织", "服装", "面料", "棉花", "化纤", "锦纶", "涤纶",
    "出口", "进口", "行情", "价格", "采购", "供应链",
    "关税", "贸易", "市场", "产业", "消费",
    "波司登", "鸭鸭", "雪中飞",
]


class CcctAdapter(BaseAdapter):
    """中国纺织品进出口商会新闻适配器"""

    platform = Platform.INDUSTRY_SITE

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        channels = task.params.get("channels", list(CHANNELS.keys()))
        limit = task.params.get("limit_per_channel", 10)
        for channel_id in channels:
            async for article in self._crawl_channel(channel_id, limit):
                yield article
            await asyncio.sleep(1.0)

    async def fetch_all(
        self,
        channels: Optional[List[str]] = None,
        limit_per_channel: int = 10,
    ) -> List[Article]:
        channels = channels or list(CHANNELS.keys())
        all_articles: List[Article] = []
        seen_ids: set = set()

        for channel_id in channels:
            async for article in self._crawl_channel(channel_id, limit_per_channel):
                if article.source_id not in seen_ids:
                    seen_ids.add(article.source_id)
                    all_articles.append(article)
            await asyncio.sleep(1.0)

        return all_articles

    async def _crawl_channel(
        self, channel_id: str, limit: int
    ) -> AsyncIterator[Article]:
        channel_name = CHANNELS.get(channel_id, channel_id)
        try:
            data = await self._get_json(
                f"{API_BASE}/api/CmsDocument/articles/{channel_id}/doc"
                f"?Page=1&PageSize={limit * 3}"
            )
        except Exception as e:
            print(f"[CCCT] {channel_name} 获取失败: {e}")
            return

        items = data.get("data") or []
        count = 0
        for item in items:
            if count >= limit:
                break
            title = item.get("biaoTi", "").strip()
            if not title:
                continue
            if not any(kw in title for kw in RELEVANCE_KEYWORDS):
                continue

            doc_id = item.get("uniqueId")
            date_str = (item.get("wenDangRiQi") or item.get("faBuShiJian") or "")[:10]

            try:
                content = await self._fetch_content(doc_id)
                await asyncio.sleep(0.8)
            except Exception:
                content = title

            article = self._make_article(doc_id, title, date_str, channel_name, content)
            if article:
                yield article
                count += 1

    async def _fetch_content(self, doc_id: int) -> str:
        data = await self._get_json(f"{API_BASE}/api/CmsDocument/{doc_id}")
        html = (data.get("data") or {}).get("content", "")
        paras = re.findall(r'<p[^>]*>(.*?)</p>', html, re.DOTALL)
        texts = []
        for p in paras:
            text = re.sub(r'<[^>]+>', '', p).strip()
            text = re.sub(r'[\s\xa0]+', ' ', text)
            if len(text) > 20:
                texts.append(text)
        return '\n'.join(texts[:15])

    def _make_article(
        self, doc_id: int, title: str, date_str: str, channel_name: str, content: str
    ) -> Optional[Article]:
        try:
            published_at = datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            published_at = datetime.now()

        if not content:
            content = title
        sid = f"ccct_{doc_id}"

        article = self._create_article(
            source_id=sid,
            source_url=f"{SITE_URL}/#/news/detail/{doc_id}",
            title=title,
            content=content[:2000],
            published_at=published_at,
            content_type=ContentType.ARTICLE,
        )
        article.relevance_score = 0.75
        article.categories = ["news", "textile_trade", channel_name]
        return article

    async def _get_json(self, url: str) -> Dict:
        import json
        import urllib.request
        headers = {
            "Referer": SITE_URL + "/",
            "Origin": SITE_URL,
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        }
        req = urllib.request.Request(url, headers=headers)
        loop = asyncio.get_event_loop()
        def _fetch():
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read().decode("utf-8", errors="ignore"))
        return await loop.run_in_executor(None, _fetch)
