"""
行业新闻适配器

专门采集羽绒/纺织/服装行业的新闻网站。
"""

import asyncio
import urllib.request
import json
import re
from datetime import datetime
from typing import AsyncIterator, List, Optional, Dict, Any
from html.parser import HTMLParser

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


class HTMLTextExtractor(HTMLParser):
    """从HTML提取纯文本"""
    def __init__(self):
        super().__init__()
        self.text_parts = []
        self.skip_tags = {'script', 'style', 'nav', 'footer', 'header'}
        self.current_skip = False

    def handle_starttag(self, tag, attrs):
        if tag in self.skip_tags:
            self.current_skip = True

    def handle_endtag(self, tag):
        if tag in self.skip_tags:
            self.current_skip = False

    def handle_data(self, data):
        if not self.current_skip:
            text = data.strip()
            if text:
                self.text_parts.append(text)

    def get_text(self):
        return '\n'.join(self.text_parts)


class IndustryNewsAdapter(BaseAdapter):
    """
    行业新闻适配器

    专门采集羽绒、纺织、服装行业的新闻网站。
    """

    platform = Platform.INDUSTRY_SITE

    # 行业新闻源配置
    NEWS_SOURCES = {
        # 羽绒行业
        "cn_down": {
            "name": "羽绒金网",
            "url": "https://www.cn-down.com",
            "type": "api",
        },
        "cfd": {
            "name": "中国羽绒信息网",
            "url": "http://www.cfd.com.cn",
            "type": "html",
            "list_url": "http://www.cfd.com.cn/news/",
        },
        # 纺织行业
        "texnet": {
            "name": "中国纺织网",
            "url": "https://www.texnet.com.cn",
            "type": "rss",
            "rss_url": "https://www.texnet.com.cn/news/rss.xml",
        },
        "tnc": {
            "name": "全球纺织网",
            "url": "https://www.tnc.com.cn",
            "type": "html",
            "list_url": "https://www.tnc.com.cn/news/",
        },
        # 服装行业
        "efu": {
            "name": "中国服装网",
            "url": "https://www.efu.com.cn",
            "type": "html",
            "list_url": "https://www.efu.com.cn/news/",
        },
        # 外贸
        "fobshanghai": {
            "name": "福步外贸论坛",
            "url": "https://bbs.fobshanghai.com",
            "type": "html",
            "list_url": "https://bbs.fobshanghai.com/forum-58-1.html",  # 纺织服装版
        },
    }

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        """
        执行爬取任务

        Args:
            task: 任务配置，params 可包含 "sources" 列表

        Yields:
            Article: 爬取到的文章
        """
        sources = task.params.get("sources", ["cn_down", "texnet"])

        for source_id in sources:
            source = self.NEWS_SOURCES.get(source_id)
            if not source:
                continue

            try:
                if source["type"] == "api":
                    async for article in self._crawl_api(source_id, source):
                        yield article
                elif source["type"] == "html":
                    async for article in self._crawl_html(source_id, source):
                        yield article
                elif source["type"] == "rss":
                    async for article in self._crawl_rss(source_id, source):
                        yield article

                await asyncio.sleep(1)
            except Exception as e:
                print(f"[IndustryNews] {source['name']} 采集失败: {e}")

    async def _crawl_api(self, source_id: str, source: Dict) -> AsyncIterator[Article]:
        """API类型爬取（如羽绒金网）"""
        # 复用 IndustryAdapter 的逻辑
        from .industry_adapter import IndustryAdapter
        adapter = IndustryAdapter()

        class Task:
            params = {'site': source_id}

        async for article in adapter.crawl(Task()):
            yield article

    async def _crawl_html(self, source_id: str, source: Dict) -> AsyncIterator[Article]:
        """HTML页面爬取"""
        # 简化实现：先返回一个占位文章
        yield self._create_article(
            source_id=f"{source_id}_placeholder",
            source_url=source["url"],
            title=f"【{source['name']}】待采集",
            content=f"数据源: {source['name']} ({source['url']})",
            published_at=datetime.now(),
        )

    async def _crawl_rss(self, source_id: str, source: Dict) -> AsyncIterator[Article]:
        """RSS订阅爬取"""
        rss_url = source.get("rss_url")
        if not rss_url:
            return

        try:
            import xml.etree.ElementTree as ET

            req = urllib.request.Request(rss_url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                content = resp.read().decode('utf-8', errors='ignore')

            root = ET.fromstring(content)

            for item in root.findall('.//item')[:30]:
                title = item.findtext('title', '')
                link = item.findtext('link', '')
                description = item.findtext('description', '')

                if not title:
                    continue

                # 清理HTML
                content = self._strip_html(description)

                yield self._create_article(
                    source_id=f"{source_id}_{hash(link) % 100000}",
                    source_url=link,
                    title=title,
                    content=content[:500],
                    published_at=datetime.now(),
                )

            print(f"[IndustryNews] {source['name']} RSS -> 采集成功")

        except Exception as e:
            print(f"[IndustryNews] {source['name']} RSS 失败: {e}")

    @staticmethod
    def _strip_html(html: str) -> str:
        """清理HTML标签"""
        if not html:
            return ""
        extractor = HTMLTextExtractor()
        try:
            extractor.feed(html)
            return extractor.get_text()
        except:
            return re.sub(r'<[^>]+>', '', html)
