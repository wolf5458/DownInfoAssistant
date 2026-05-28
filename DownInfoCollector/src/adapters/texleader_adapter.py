"""
纺织导报适配器 (texleader.com.cn)

采集纺织导报行业新闻，包含热点/焦点、行业新闻、市场评述等栏目。
使用 curl_cffi Chrome 模拟，无需 Playwright。
"""

import asyncio
import re
from datetime import datetime
from typing import List, Optional, Dict, Any, AsyncIterator

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


BASE_URL = "https://www.texleader.com.cn"

# 栏目配置：channel_id -> 栏目名
# channel-62 已停更（最后更新 2025-04），已移除
CHANNELS = {
    "channel-63": "行业新闻",
    "channel-66": "海外传真",
    "channel-67": "市场评述",
}

# 羽绒/纺织行业相关关键词（用于标题过滤）
RELEVANCE_KEYWORDS = [
    "羽绒", "鹅绒", "鸭绒", "羽毛", "绒子", "蓬松度",
    "纺织", "服装", "面料", "棉花", "化纤", "锦纶", "涤纶",
    "出口", "进口", "行情", "价格", "采购", "供应链",
    "波司登", "鸭鸭", "雪中飞", "艾莱依",
    "关税", "贸易", "市场", "产业",
]


class TexleaderAdapter(BaseAdapter):
    """纺织导报新闻适配器"""

    platform = Platform.INDUSTRY_SITE

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        channels = task.params.get("channels", list(CHANNELS.keys()))
        limit_per_channel = task.params.get("limit_per_channel", 10)
        for channel_id in channels:
            async for article in self._crawl_channel(channel_id, limit_per_channel):
                yield article
            await asyncio.sleep(1.5)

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
            await asyncio.sleep(1.5)

        return all_articles

    async def _crawl_channel(
        self, channel_id: str, limit: int
    ) -> AsyncIterator[Article]:
        channel_name = CHANNELS.get(channel_id, channel_id)
        try:
            links = await self._fetch_channel_links(channel_id)
        except Exception as e:
            print(f"[Texleader] {channel_name} 列表获取失败: {e}")
            return

        fetched = 0
        for rel_url in links:
            if fetched >= limit:
                break
            article_url = f"{BASE_URL}/{rel_url}"
            try:
                article = await self._fetch_article(article_url, channel_name)
                if article:
                    yield article
                    fetched += 1
                await asyncio.sleep(0.8)
            except Exception as e:
                print(f"[Texleader] 文章获取失败 {rel_url}: {e}")

    async def _fetch_channel_links(self, channel_id: str) -> List[str]:
        """获取栏目页文章链接列表"""
        url = f"{BASE_URL}/{channel_id}.html"
        html = await self._get(url)
        links = re.findall(r'href="(article-\d+\.html)"', html)
        # deduplicate while preserving order
        seen: set = set()
        unique = []
        for l in links:
            if l not in seen:
                seen.add(l)
                unique.append(l)
        return unique

    async def _fetch_article(
        self, url: str, channel_name: str
    ) -> Optional[Article]:
        html = await self._get(url)

        # Title
        title_m = re.search(r"<title>([^<]+)</title>", html)
        if not title_m:
            return None
        title = title_m.group(1).strip()
        # Remove site suffix
        title = re.sub(r"\s*[-|｜]\s*纺织导报.*$", "", title).strip()

        if not title or len(title) < 5:
            return None

        # Relevance filter on title
        if not any(kw in title for kw in RELEVANCE_KEYWORDS):
            return None

        # Date: AT div contains "X月X日" or "YYYY年X月X日"
        published_at = datetime.now()
        at_m = re.search(
            r'<div[^>]*class="AT"[^>]*>(.*?)</div>', html, re.DOTALL
        )
        if at_m:
            at_text = at_m.group(1)
            full_date = re.search(r'(\d{4})年(\d{1,2})月(\d{1,2})', at_text)
            short_date = re.search(r'(\d{1,2})月(\d{1,2})日', at_text)
            try:
                if full_date:
                    published_at = datetime(
                        int(full_date.group(1)),
                        int(full_date.group(2)),
                        int(full_date.group(3)),
                    )
                elif short_date:
                    month, day = int(short_date.group(1)), int(short_date.group(2))
                    year = datetime.now().year
                    if month > datetime.now().month:
                        year -= 1
                    published_at = datetime(year, month, day)
            except ValueError:
                pass

        # Content: subpage_article_left up to LegalRegulatory/right_cotainer
        content = ""
        body_m = re.search(
            r'<div[^>]*class="subpage_article_left"[^>]*>(.*?)'
            r'<div[^>]*class="(?:LegalRegulatory|right_cotainer)',
            html,
            re.DOTALL,
        )
        if body_m:
            raw = body_m.group(1)
            # Strip breadcrumb, AT header (title+date), and nav elements
            raw = re.sub(
                r'<div[^>]*class="news-title[^"]*"[^>]*>.*?</div>', "", raw, flags=re.DOTALL
            )
            raw = re.sub(
                r'<div[^>]*class="AT"[^>]*>.*?</div>', "", raw, flags=re.DOTALL
            )
            raw = re.sub(r"<[^>]+>", " ", raw)
            content = re.sub(r"\s+", " ", raw).strip()
            # Remove leading breadcrumb text
            content = re.sub(r"^返回首页\s*", "", content).strip()

        if not content:
            content = title

        source_id = re.search(r"article-(\d+)\.html", url)
        sid = f"texleader_{source_id.group(1)}" if source_id else f"texleader_{hash(url) % 10**9}"

        article = self._create_article(
            source_id=sid,
            source_url=url,
            title=title,
            content=content[:2000],
            published_at=published_at,
            content_type=ContentType.ARTICLE,
        )
        article.relevance_score = 0.75
        article.categories = ["news", "textile", channel_name]
        return article

    async def _get(self, url: str) -> str:
        """使用 curl_cffi 获取页面"""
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
