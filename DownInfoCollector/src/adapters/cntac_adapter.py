"""
中国纺织工业联合会适配器 (cntac.org.cn)

采集行业发展、数据分析、政策法规、国际动态等栏目。
"""

import asyncio
import re
import html as html_lib
from datetime import datetime
from typing import List, Optional, Dict, Any, AsyncIterator

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


BASE_URL = "https://www.cntac.org.cn"

CHANNELS = {
    "zixun/hangye": "行业发展",
    "zixun/shuju": "数据分析",
    "zixun/zhengce": "政策法规",
    "zixun/guoji": "国际动态",
    "zixun/zhuanjia": "一线之声",
    "dongtai": "工作动态",
}

RELEVANCE_KEYWORDS = [
    "羽绒", "鹅绒", "鸭绒", "羽毛", "绒子",
    "纺织", "服装", "面料", "棉花", "化纤", "锦纶", "涤纶",
    "出口", "进口", "行情", "价格", "采购", "供应链",
    "关税", "贸易", "市场", "产业", "消费",
    "波司登", "鸭鸭", "雪中飞",
]


class CntacAdapter(BaseAdapter):
    """中国纺织工业联合会新闻适配器"""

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
        channel_name = CHANNELS.get(channel_path, channel_path.split("/")[-1])
        try:
            html = await self._get(f"{BASE_URL}/{channel_path}/")
        except Exception as e:
            print(f"[CNTAC] {channel_name} 获取失败: {e}")
            return

        items = self._parse_listing(html, channel_path)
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

    def _parse_listing(self, html: str, channel_path: str) -> List[Dict]:
        """从列表页提取文章信息"""
        items = re.findall(
            r'<span>\s*(\d{2}-\d{2})\s*</span>.*?'
            r'href="\./(\d{6})/(t(\d{8})_(\d+)\.html)"[^>]*>([^<]{5,100})</a>',
            html,
            re.DOTALL,
        )
        results = []
        for date_md, ym, fname, date8, doc_id, title in items:
            year = ym[:4]
            month = date_md[:2]
            day = date_md[3:]
            date_str = f"{year}-{month}-{day}"
            url = f"{BASE_URL}/{channel_path}/{ym}/{fname}"
            results.append({
                "url": url,
                "doc_id": doc_id,
                "title": html_lib.unescape(title.strip()),
                "date_str": date_str,
            })
        return results

    async def _fetch_article_content(self, url: str) -> str:
        html = await self._get(url)
        paras = re.findall(r'<p[^>]*>(.*?)</p>', html, re.DOTALL)
        texts = []
        nav_noise = {'首页', '登录', '注册', '版权', '备案', '返回'}
        for p in paras:
            text = re.sub(r'<[^>]+>', '', p).strip()
            text = re.sub(r'[\s\xa0]+', ' ', text)
            if len(text) > 20 and not any(n in text for n in nav_noise):
                texts.append(text)
        return '\n'.join(texts[:15])

    def _make_article(self, item: Dict, channel_name: str, content: str) -> Optional[Article]:
        try:
            published_at = datetime.strptime(item["date_str"], "%Y-%m-%d")
        except ValueError:
            published_at = datetime.now()

        if not content:
            content = item["title"]
        sid = f"cntac_{item['doc_id']}"

        article = self._create_article(
            source_id=sid,
            source_url=item["url"],
            title=item["title"],
            content=content[:2000],
            published_at=published_at,
            content_type=ContentType.ARTICLE,
        )
        article.relevance_score = 0.72
        article.categories = ["news", "textile", channel_name]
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
