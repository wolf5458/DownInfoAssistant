"""
行业网站适配器

采集羽绒行业专业网站的价格和新闻数据。
支持：
- cn-down.com (羽绒金网) - 价格和新闻
- cfd.com.cn (中国羽绒信息网)
- downmall.com (唐贸羽绒城)
"""

import asyncio
import json
import re
import time
import urllib.request
import urllib.parse
from datetime import datetime, timedelta
from typing import AsyncIterator, List, Optional, Dict, Any
from html.parser import HTMLParser

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


class HTMLNewsExtractor(HTMLParser):
    """从HTML提取新闻链接"""
    def __init__(self):
        super().__init__()
        self.news_links = []
        self.in_link = False
        self.current_href = None
        self.current_title = ""

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.in_link = True
            for name, value in attrs:
                if name == 'href':
                    self.current_href = value

    def handle_endtag(self, tag):
        if tag == 'a':
            if self.current_href and self.current_title:
                self.news_links.append({
                    'url': self.current_href,
                    'title': self.current_title.strip()
                })
            self.in_link = False
            self.current_href = None
            self.current_title = ""

    def handle_data(self, data):
        if self.in_link and self.current_href:
            self.current_title += data


class IndustryAdapter(BaseAdapter):
    """
    行业网站适配器

    采集羽绒行业专业网站的数据。
    """

    platform = Platform.INDUSTRY_SITE

    # 支持的网站配置
    SITES = {
        "cn_down": {
            "name": "羽绒金网",
            "base_url": "https://www.cn-down.com",
            "api_base": "https://www.cn-down.com/cndown/api/portal",
        },
        "cfd": {
            "name": "中国羽绒信息网",
            "base_url": "https://www.cfd.com.cn",
        },
        "downmall": {
            "name": "唐贸羽绒城",
            "base_url": "https://www.downmall.com",
        },
    }

    # 行业新闻关键词
    INDUSTRY_KEYWORDS = [
        "羽绒", "鹅绒", "鸭绒", "羽毛",
        "羽绒服", "羽绒被", "保暖",
        "波司登", "雪中飞", "鸭鸭",
        "价格", "行情", "标准", "检测",
        "纺织", "服装", "家纺",
        "出口", "进口", "采购",
    ]

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.headers = {
            "Content-Type": "application/json; charset=UTF-8",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/html, */*",
        }

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        """
        执行爬取任务

        Args:
            task: 任务配置，params 可包含:
                - "site": 网站ID (cn_down, cfd, downmall, news)
                - "news_only": 只获取新闻，不获取价格

        Yields:
            Article: 爬取到的文章
        """
        site = task.params.get("site", "cn_down")
        news_only = task.params.get("news_only", False)

        if site == "cn_down":
            if not news_only:
                async for article in self._crawl_cn_down():
                    yield article
            async for article in self._crawl_cn_down_news():
                yield article
        elif site == "cfd":
            async for article in self._crawl_cfd():
                yield article
        elif site == "downmall":
            async for article in self._crawl_downmall():
                yield article
        elif site == "news":
            async for article in self._crawl_industry_news():
                yield article
        else:
            raise ValueError(f"Unknown site: {site}")

    # ========== 价格数据采集 ==========

    async def _crawl_cn_down(self) -> AsyncIterator[Article]:
        """
        爬取羽绒金网价格数据
        """
        try:
            date = await self._get_cn_down_last_date()
            if not date:
                return

            price_data = await self._get_cn_down_prices(date)

            if price_data:
                article = self._create_article(
                    source_id=f"cn_down_price_{date}",
                    source_url="https://www.cn-down.com/market",
                    title=f"羽绒金网行情日报 - {date}",
                    content=self._format_price_content(price_data),
                    published_at=datetime.strptime(date, "%Y-%m-%d"),
                    content_type=ContentType.ARTICLE,
                )
                article.categories = ["market", "price"]
                yield article

        except Exception as e:
            print(f"[cn_down] 爬取失败: {e}")

    # ========== 新闻采集 ==========

    async def _crawl_cn_down_news(self) -> AsyncIterator[Article]:
        """
        爬取羽绒金网新闻动态
        """
        try:
            # 尝试获取新闻列表页
            news_url = "https://www.cn-down.com/news"
            html = await self._fetch_html(news_url)

            if html:
                # 解析新闻链接
                extractor = HTMLNewsExtractor()
                extractor.feed(html)

                for link in extractor.news_links[:10]:
                    title = link['title']
                    if self._is_industry_news(title):
                        url = link['url']
                        if not url.startswith('http'):
                            url = "https://www.cn-down.com" + url

                        detail_html = await self._fetch_html(url)
                        content = self._extract_content(detail_html) if detail_html else title

                        article = self._create_article(
                            source_id=f"cn_down_news_{hash(url) % 100000}",
                            source_url=url,
                            title=title,
                            content=content[:800],
                            published_at=datetime.now(),
                            content_type=ContentType.NEWS,
                        )
                        article.categories = ["news"]
                        yield article

                        await asyncio.sleep(1)

        except Exception as e:
            print(f"[cn_down_news] 爬取失败: {e}")

    async def _crawl_industry_news(self) -> AsyncIterator[Article]:
        """综合行业新闻采集"""
        sources = [
            ("cn_down_news", self._crawl_cn_down_news()),
        ]

        for source_name, crawler in sources:
            try:
                count = 0
                async for article in crawler:
                    yield article
                    count += 1
                    if count >= 5:
                        break
            except Exception as e:
                print(f"[{source_name}] 采集失败: {e}")

    async def _crawl_cfd(self) -> AsyncIterator[Article]:
        """爬取中国羽绒信息网"""
        print("[cfd] 爬取功能待实现")
        return
        yield  # 使函数成为生成器

    async def _crawl_downmall(self) -> AsyncIterator[Article]:
        """爬取唐贸羽绒城"""
        print("[downmall] 爬取功能待实现")
        return
        yield  # 使函数成为生成器

    # ========== HTML 辅助方法 ==========

    async def _fetch_html(self, url: str) -> Optional[str]:
        """获取HTML页面"""
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept": "text/html,application/xhtml+xml,*/*",
            })
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.read().decode('utf-8', errors='ignore')
        except Exception as e:
            print(f"[fetch] {url} 失败: {e}")
            return None

    def _extract_content(self, html: str) -> str:
        """从HTML提取正文"""
        if not html:
            return ""

        html = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL)
        html = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.DOTALL)

        paragraphs = re.findall(r'<p[^>]*>(.*?)</p>', html, re.DOTALL)
        texts = []
        for p in paragraphs:
            text = re.sub(r'<[^>]+>', '', p).strip()
            if len(text) > 20:
                texts.append(text)

        return '\n'.join(texts[:10])

    def _is_industry_news(self, title: str) -> bool:
        """判断是否为行业相关新闻"""
        for kw in self.INDUSTRY_KEYWORDS:
            if kw in title:
                return True
        return False

    # ========== CN-Down API 封装 ==========

    async def _get_cn_down_last_date(self) -> Optional[str]:
        """获取羽绒金网最新数据日期"""
        try:
            url = "https://www.cn-down.com/cndown/api/portal/featherPrice/lastDataDate"
            data = await self._async_post(url, {})
            if data.get("code") == 200:
                return data.get("data", "")
        except Exception as e:
            print(f"[cn_down] 获取日期失败: {e}")
        return None

    async def _get_cn_down_prices(self, date: str) -> Dict[str, Any]:
        """获取羽绒金网价格数据"""
        try:
            standards_url = "https://www.cn-down.com/cndown/api/portal/featherStandard/getFeatherStandardList"
            standards_data = await self._async_get(standards_url)

            if standards_data.get("code") != 200:
                return {}

            standards = standards_data.get("data", [])
            result = {}

            for std in standards:
                std_id = std.get("id")
                std_name = std.get("name", "")

                price_url = "https://www.cn-down.com/cndown/api/portal/featherPrice/getFeatherPriceDataList"
                price_data = await self._async_post(price_url, {
                    "standardId": str(std_id),
                    "publishDate": date
                })

                if price_data.get("code") == 200 and price_data.get("data"):
                    result[std_name] = price_data["data"]

            return result

        except Exception as e:
            print(f"[cn_down] 获取价格失败: {e}")
            return {}

    def _format_price_content(self, price_data: Dict[str, Any]) -> str:
        """将价格数据格式化为文章内容"""
        lines = ["# 羽绒行情价格数据\n"]

        for std_name, data in price_data.items():
            lines.append(f"\n## {std_name}\n")

            if isinstance(data, dict):
                for category, prices in data.items():
                    lines.append(f"\n### {category}\n")
                    if isinstance(prices, list):
                        for item in prices:
                            if isinstance(item, dict):
                                name = item.get("name", "")
                                price = item.get("price", "")
                                unit = item.get("unit", "万元/吨")
                                lines.append(f"- {name}: {price} {unit}")

        return "\n".join(lines)

    # ========== HTTP 辅助方法 ==========

    async def _async_get(self, url: str, retries: int = 3) -> Dict[str, Any]:
        """异步 GET 请求"""
        for attempt in range(retries):
            try:
                req = urllib.request.Request(url, headers=self.headers, method="GET")
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except Exception as e:
                if attempt < retries - 1:
                    await asyncio.sleep(2)
        return {"code": -1, "data": None}

    async def _async_post(
        self,
        url: str,
        payload: Dict[str, Any],
        retries: int = 3
    ) -> Dict[str, Any]:
        """异步 POST 请求"""
        data = json.dumps(payload).encode("utf-8")
        headers = {**self.headers, "Content-Type": "application/json; charset=UTF-8"}

        for attempt in range(retries):
            try:
                req = urllib.request.Request(url, data=data, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except Exception as e:
                if attempt < retries - 1:
                    await asyncio.sleep(2)
        return {"code": -1, "data": None}

    async def get_latest_prices(self) -> Dict[str, Any]:
        """获取最新价格数据（便捷方法）"""
        date = await self._get_cn_down_last_date()
        if not date:
            return {}
        return await self._get_cn_down_prices(date)
