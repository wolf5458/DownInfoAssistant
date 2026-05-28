"""
中国化学纤维工业协会适配器 (ccfa.com.cn)

采集行业要闻、政策法规、行业研究等栏目。
"""

import asyncio
import re
import html as html_lib
from datetime import datetime
from typing import List, Optional, Dict, Any, AsyncIterator

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


BASE_URL = "https://www.ccfa.com.cn"

CHANNELS = {
    "14": "行业要闻",
    "16": "政策法规",
    "20": "行业研究",
}

RELEVANCE_KEYWORDS = [
    "羽绒", "鹅绒", "鸭绒", "羽毛", "绒子",
    "纺织", "服装", "面料", "化纤", "锦纶", "涤纶", "聚酯", "尼龙",
    "出口", "进口", "行情", "价格", "采购", "供应链",
    "关税", "贸易", "市场", "产业", "消费",
    "波司登", "鸭鸭", "雪中飞",
]


class CcfaAdapter(BaseAdapter):
    """中国化学纤维工业协会新闻适配器"""

    platform = Platform.INDUSTRY_SITE

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        channels = task.params.get("channels", list(CHANNELS.keys()))
        limit = task.params.get("limit_per_channel", 8)
        for channel_id in channels:
            async for article in self._crawl_channel(channel_id, limit):
                yield article
            await asyncio.sleep(1.0)

    async def fetch_all(
        self,
        channels: Optional[List[str]] = None,
        limit_per_channel: int = 8,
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
            html = await self._get(f"{BASE_URL}/{channel_id}/index.html")
        except Exception as e:
            print(f"[CCFA] {channel_name} 获取失败: {e}")
            return

        items = self._parse_listing(html, channel_id)
        count = 0
        for item in items:
            if count >= limit:
                break
            if not any(kw in item["title"] for kw in RELEVANCE_KEYWORDS):
                continue
            try:
                content = await self._fetch_article_content(item["url"])
                await asyncio.sleep(0.8)
            except Exception:
                content = item["title"]
            article = self._make_article(item, channel_name, content)
            if article:
                yield article
                count += 1

    def _parse_listing(self, html: str, channel_id: str) -> List[Dict]:
        """从列表页提取文章信息"""
        items = re.findall(
            r'href="(/' + channel_id + r'/(\d{6})/(\d+)\.html)"[^>]*>([^<]{5,100})</a>'
            r'.*?(\d{4}-\d{2}-\d{2})',
            html,
            re.DOTALL,
        )
        results = []
        for url, ym, doc_id, title, date_str in items:
            results.append({
                "url": f"{BASE_URL}{url}",
                "doc_id": doc_id,
                "title": html_lib.unescape(title.strip()),
                "date_str": date_str,
            })
        return results

    async def _fetch_article_content(self, url: str) -> str:
        html = await self._get(url)
        paras = re.findall(r'<p[^>]*>(.*?)</p>', html, re.DOTALL)
        texts = []
        for p in paras:
            text = re.sub(r'<[^>]+>', '', p).strip()
            text = re.sub(r'\s+', ' ', text)
            if len(text) > 20:
                texts.append(text)
        return '\n'.join(texts[:15])

    def _make_article(self, item: Dict, channel_name: str, content: str) -> Optional[Article]:
        try:
            published_at = datetime.strptime(item["date_str"], "%Y-%m-%d")
        except ValueError:
            published_at = datetime.now()

        if not content:
            content = item["title"]
        sid = f"ccfa_{item['doc_id']}"

        article = self._create_article(
            source_id=sid,
            source_url=item["url"],
            title=item["title"],
            content=content[:2000],
            published_at=published_at,
            content_type=ContentType.ARTICLE,
        )
        article.relevance_score = 0.70
        article.categories = ["news", "chemical_fiber", channel_name]
        return article

    async def _get(self, url: str) -> str:
        try:
            from curl_cffi import requests as cffi_requests
            resp = cffi_requests.get(
                url,
                impersonate="chrome120",
                timeout=15,
                headers={"Accept-Language": "zh-CN,zh;q=0.9"},
            )
            return resp.text
        except ImportError:
            import urllib.request
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                },
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.read().decode("utf-8", errors="ignore")
