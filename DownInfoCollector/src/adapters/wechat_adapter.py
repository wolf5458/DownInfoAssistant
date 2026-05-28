"""
微信文章提取器

直接从微信公众号文章URL提取内容。
使用 curl_cffi 进行浏览器伪装。
"""

import asyncio
import re
import json
import hashlib
from datetime import datetime
from typing import Optional, Dict, Any, List
from html.parser import HTMLParser

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


class WeChatArticleExtractor(BaseAdapter):
    """
    微信公众号文章提取器

    从微信公众号文章URL提取标题、内容、作者等信息。
    """

    platform = Platform.WECHAT

    # 微信文章URL正则
    WECHAT_URL_PATTERN = re.compile(
        r'https?://mp\.weixin\.qq\.com/s/([a-zA-Z0-9_-]+)'
    )

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": "https://mp.weixin.qq.com/",
        }

    async def crawl(self, task: CrawlingTask) -> Any:
        """执行爬取任务"""
        urls = task.params.get("urls", [])
        for url in urls:
            article = await self.extract(url)
            if article:
                yield article

    async def extract(self, url: str) -> Optional[Article]:
        """
        从URL提取微信文章

        Args:
            url: 微信公众号文章URL

        Returns:
            Article对象，失败返回None
        """
        # 验证URL格式
        match = self.WECHAT_URL_PATTERN.match(url)
        if not match:
            print(f"[WeChat] 非微信文章URL: {url}")
            return None

        try:
            # 尝试使用 curl_cffi
            html = await self._fetch_with_curl_cffi(url)
            if not html:
                # 回退到 urllib
                html = await self._fetch_with_urllib(url)

            if not html:
                return None

            # 解析HTML
            return self._parse_html(html, url)

        except Exception as e:
            print(f"[WeChat] 提取失败 {url}: {e}")
            return None

    async def _fetch_with_curl_cffi(self, url: str) -> Optional[str]:
        """使用 curl_cffi 获取页面"""
        try:
            from curl_cffi import requests

            resp = requests.get(
                url,
                headers=self.headers,
                impersonate="chrome",
                timeout=20,
            )
            return resp.text

        except ImportError:
            return None
        except Exception as e:
            print(f"[WeChat] curl_cffi 失败: {e}")
            return None

    async def _fetch_with_urllib(self, url: str) -> Optional[str]:
        """使用 urllib 获取页面"""
        try:
            import urllib.request

            req = urllib.request.Request(url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.read().decode('utf-8', errors='ignore')

        except Exception as e:
            print(f"[WeChat] urllib 失败: {e}")
            return None

    def _parse_html(self, html: str, url: str) -> Optional[Article]:
        """解析微信文章HTML"""
        try:
            # 提取标题
            title_match = re.search(
                r'<meta property="og:title" content="([^"]+)"',
                html
            )
            if not title_match:
                title_match = re.search(r'<h1[^>]*class="rich_media_title"[^>]*>([^<]+)</h1>', html)
            title = title_match.group(1).strip() if title_match else ""

            # 提取作者
            author_match = re.search(
                r'<a[^>]*id="js_name"[^>]*>([^<]+)</a>',
                html
            )
            author = author_match.group(1).strip() if author_match else ""

            # 提取发布时间
            time_match = re.search(
                r'var publish_time = "(\d+)"',
                html
            )
            if time_match:
                publish_time = datetime.fromtimestamp(int(time_match.group(1)))
            else:
                publish_time = datetime.now()

            # 提取内容
            content_match = re.search(
                r'<div[^>]*id="js_content"[^>]*>(.*?)</div>\s*<div[^>]*class="rich_media_tool"',
                html,
                re.DOTALL
            )
            if content_match:
                content_html = content_match.group(1)
                content = self._strip_html(content_html)
            else:
                content = ""

            # 提取图片
            images = re.findall(r'data-src="([^"]+)"', html)
            images = [img for img in images if img.startswith('http')][:10]

            # 生成ID
            url_hash = hashlib.md5(url.encode()).hexdigest()[:12]

            return self._create_article(
                source_id=f"mp_{url_hash}",
                source_url=url,
                title=title,
                content=content[:2000],
                published_at=publish_time,
                author_name=author,
                images=images,
            )

        except Exception as e:
            print(f"[WeChat] 解析失败: {e}")
            return None

    @staticmethod
    def _strip_html(html: str) -> str:
        """清理HTML标签"""
        # 移除script和style
        html = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL)
        html = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.DOTALL)
        # 移除所有HTML标签
        text = re.sub(r'<[^>]+>', '', html)
        # 清理空白
        text = re.sub(r'\s+', ' ', text)
        return text.strip()

    async def extract_batch(self, urls: List[str]) -> List[Article]:
        """
        批量提取微信文章

        Args:
            urls: URL列表

        Returns:
            文章列表
        """
        articles = []
        for url in urls:
            article = await self.extract(url)
            if article:
                articles.append(article)
            await asyncio.sleep(2)  # 避免请求过快

        print(f"[WeChat] 批量提取完成: {len(articles)}/{len(urls)}")
        return articles


# 预定义的羽绒行业公众号文章URL（示例）
WECHAT_ARTICLE_URLS = [
    # 可以添加已知的行业公众号文章URL
    # 例如："https://mp.weixin.qq.com/s/xxxxx"
]
