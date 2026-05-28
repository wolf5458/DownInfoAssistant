"""
中国服装协会适配器 (cnga.org.cn)

采集服装行业动态、行业观察、外贸出口、政策解读等栏目。
"""

import asyncio
import re
import html as html_lib
from datetime import datetime
from typing import List, Optional, Dict, Any, AsyncIterator

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


BASE_URL = "https://www.cnga.org.cn"

CHANNELS = {
    "/cngahtml/xwzx/hygc/": "行业观察",
    "/cngahtml/xwzx/wmck/": "外贸出口",
    "/cngahtml/xwzx/cyyj/": "产业研究",
    "/cngahtml/xwzx/zcjd/": "政策解读",
}

RELEVANCE_KEYWORDS = [
    "羽绒", "鹅绒", "鸭绒", "羽毛", "绒子",
    "纺织", "服装", "面料", "棉花", "化纤", "锦纶", "涤纶",
    "出口", "进口", "行情", "价格", "采购", "供应链",
    "关税", "贸易", "市场", "产业", "消费", "品牌",
    "波司登", "鸭鸭", "雪中飞",
]


class CngaAdapter(BaseAdapter):
    """中国服装协会新闻适配器"""

    platform = Platform.INDUSTRY_SITE

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        channels = task.params.get("channels", list(CHANNELS.keys()))
        limit = task.params.get("limit_per_channel", 8)
        for channel_path in channels:
            async for article in self._crawl_channel(channel_path, limit):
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

        for channel_path in channels:
            async for article in self._crawl_channel(channel_path, limit_per_channel):
                if article.source_id not in seen_ids:
                    seen_ids.add(article.source_id)
                    all_articles.append(article)
            await asyncio.sleep(1.0)

        return all_articles

    async def _crawl_channel(
        self, channel_path: str, limit: int
    ) -> AsyncIterator[Article]:
        channel_name = CHANNELS.get(channel_path, channel_path.split("/")[-2])
        try:
            html = await self._get(f"{BASE_URL}{channel_path}")
        except Exception as e:
            print(f"[CNGA] {channel_name} 获取失败: {e}")
            return

        items = self._parse_listing(html, channel_path)
        count = 0
        for item in items:
            if count >= limit:
                break
            if not any(kw in item["title"] for kw in RELEVANCE_KEYWORDS):
                continue
            article = self._make_article(item, channel_name)
            if article:
                yield article
                count += 1

    def _parse_listing(self, html: str, channel_path: str) -> List[Dict]:
        """从列表页提取文章信息"""
        # Extract category from path like /cngahtml/xwzx/hygc/
        cat_m = re.search(r"/xwzx/(\w+)/", channel_path)
        if not cat_m:
            return []
        cat = cat_m.group(1)

        # Pattern: href="/cngahtml/xwzx/{cat}/{date}/{id}.html"
        # followed by title in <b>...</b> and snippet in .introduction
        items = re.findall(
            r'href="(/cngahtml/xwzx/' + cat + r'/(\d{8})/(\d+)\.html)"[^>]*>'
            r'.*?<div[^>]*class="name"[^>]*><b>([^<]+)</b></div>'
            r'.*?<div[^>]*class="introduction"[^>]*>(.*?)</div>'
            r'.*?<div[^>]*class="time"[^>]*>(\d{4}-\d{2}-\d{2})</div>',
            html,
            re.DOTALL,
        )

        results = []
        for url, date_dir, doc_id, title, snippet, date_str in items:
            results.append({
                "url": f"{BASE_URL}{url}",
                "doc_id": doc_id,
                "title": html_lib.unescape(title.strip()),
                "snippet": re.sub(r"\s+", " ", html_lib.unescape(
                    re.sub(r"<[^>]+>", "", snippet)
                )).strip(),
                "date_str": date_str,
            })
        return results

    def _make_article(self, item: Dict, channel_name: str) -> Optional[Article]:
        try:
            published_at = datetime.strptime(item["date_str"], "%Y-%m-%d")
        except ValueError:
            published_at = datetime.now()

        content = item["snippet"] if len(item["snippet"]) > 10 else item["title"]
        sid = f"cnga_{item['doc_id']}"

        article = self._create_article(
            source_id=sid,
            source_url=item["url"],
            title=item["title"],
            content=content[:1000],
            published_at=published_at,
            content_type=ContentType.ARTICLE,
        )
        article.relevance_score = 0.72
        article.categories = ["news", "apparel", channel_name]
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
