"""
NewsCrawler MCP 适配器

通过调用 NewsCrawler 的 MCP Server 来提取文章内容。
主要用于：微信公众号文章、今日头条、网易新闻等
"""

import asyncio
import hashlib
import httpx
import re
from datetime import datetime
from typing import AsyncIterator, List, Optional, Dict, Any

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


class NewsCrawlerAdapter(BaseAdapter):
    """
    NewsCrawler MCP 适配器

    通过 HTTP 调用 NewsCrawler 的 MCP Server 来提取文章内容。
    主要用于从 URL 提取文章内容。
    """

    platform = Platform.WECHAT  # 默认平台

    # 平台检测正则
    PLATFORM_PATTERNS = {
        Platform.WECHAT: r"mp\.weixin\.qq\.com",
        Platform.TOUTIAO: r"toutiao\.com",
        Platform.INDUSTRY_SITE: r"163\.com|sohu\.com|qq\.com",
    }

    def __init__(
        self,
        mcp_endpoint: str = "http://localhost:8001",
        config: Optional[Dict[str, Any]] = None
    ):
        """
        初始化适配器

        Args:
            mcp_endpoint: NewsCrawler MCP Server 地址
            config: 额外配置
        """
        super().__init__(config)
        self.mcp_endpoint = mcp_endpoint.rstrip("/")
        self.client = httpx.AsyncClient(timeout=60.0)

    async def setup(self) -> None:
        """检查 MCP Server 是否可用"""
        try:
            resp = await self.client.get(f"{self.mcp_endpoint}/health")
            if resp.status_code == 200:
                print(f"[NewsCrawler] MCP Server 连接成功: {self.mcp_endpoint}")
                self._initialized = True
            else:
                print(f"[NewsCrawler] MCP Server 状态异常: {resp.status_code}")
        except Exception as e:
            print(f"[NewsCrawler] 无法连接 MCP Server: {e}")
            print(f"  请确保 NewsCrawler MCP Server 正在运行: {self.mcp_endpoint}")

    async def teardown(self) -> None:
        """关闭连接"""
        await self.client.aclose()
        self._initialized = False

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        """
        执行爬取任务

        Args:
            task: 任务配置，params 应包含 "urls" 字段

        Yields:
            Article: 爬取到的文章
        """
        urls = task.params.get("urls", [])

        for url in urls:
            article = await self.extract_article(url)
            if article:
                yield article

    async def extract_article(self, url: str) -> Optional[Article]:
        """
        从 URL 提取文章内容

        Args:
            url: 文章 URL

        Returns:
            文章对象，失败返回 None
        """
        # 检测平台
        platform = self._detect_platform(url)

        # 调用 MCP Server
        result = await self._call_mcp("extract_article", {"url": url})

        if "error" in result:
            print(f"[NewsCrawler] 提取失败: {url}")
            return None

        return self._parse_article(result, platform, url)

    async def extract_batch(self, urls: List[str]) -> List[Article]:
        """
        批量提取文章

        Args:
            urls: URL 列表

        Returns:
            文章列表
        """
        articles = []
        for url in urls:
            article = await self.extract_article(url)
            if article:
                articles.append(article)
            await asyncio.sleep(1)  # 避免请求过快

        print(f"[NewsCrawler] 批量提取完成: {len(articles)}/{len(urls)}")
        return articles

    async def _call_mcp(
        self,
        tool_name: str,
        arguments: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        调用 MCP Server 的工具

        Args:
            tool_name: 工具名称
            arguments: 工具参数

        Returns:
            工具返回结果
        """
        url = f"{self.mcp_endpoint}/tools/{tool_name}"
        try:
            resp = await self.client.post(url, json=arguments)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as e:
            print(f"[NewsCrawler] MCP 调用失败: {tool_name} - {e}")
            return {"error": str(e)}

    def _detect_platform(self, url: str) -> Platform:
        """
        根据 URL 检测平台

        Args:
            url: 文章 URL

        Returns:
            平台枚举
        """
        for platform, pattern in self.PLATFORM_PATTERNS.items():
            if re.search(pattern, url):
                return platform

        return Platform.WECHAT  # 默认

    def _parse_article(
        self,
        data: Dict[str, Any],
        platform: Platform,
        url: str
    ) -> Optional[Article]:
        """
        解析文章数据

        Args:
            data: MCP 返回的数据
            platform: 平台
            url: 原始 URL

        Returns:
            Article 对象
        """
        try:
            # 提取字段
            title = data.get("title", "")
            content_items = data.get("contents", [])

            # 组合正文
            text_parts = []
            for item in content_items:
                if item.get("type") == "text":
                    text_parts.append(item.get("content", ""))

            content = "\n\n".join(text_parts)

            # 提取图片
            images = [
                item.get("content")
                for item in content_items
                if item.get("type") == "image"
            ]

            # 元信息
            meta = data.get("meta_info", {})
            author_name = meta.get("author_name", "")
            publish_time_str = meta.get("publish_time", "")

            # 解析时间
            if publish_time_str:
                try:
                    published_at = datetime.strptime(publish_time_str, "%Y-%m-%d %H:%M:%S")
                except:
                    published_at = datetime.now()
            else:
                published_at = datetime.now()

            # 生成 ID
            news_id = data.get("news_id") or hashlib.md5(url.encode()).hexdigest()[:12]

            return self._create_article(
                source_id=news_id,
                source_url=url,
                title=title,
                content=content,
                published_at=published_at,
                content_type=ContentType.ARTICLE,
                author_name=author_name,
                images=images,
            )

        except Exception as e:
            print(f"[NewsCrawler] 解析文章失败: {e}")
            return None


class WeChatAdapter(NewsCrawlerAdapter):
    """微信公众号专用适配器"""

    platform = Platform.WECHAT

    async def extract_mp_article(self, url: str) -> Optional[Article]:
        """提取微信公众号文章"""
        if "mp.weixin.qq.com" not in url:
            print(f"[WeChat] 非微信公众号链接: {url}")
            return None

        return await self.extract_article(url)

    async def extract_mp_articles(self, urls: List[str]) -> List[Article]:
        """批量提取微信公众号文章"""
        mp_urls = [url for url in urls if "mp.weixin.qq.com" in url]
        return await self.extract_batch(mp_urls)
