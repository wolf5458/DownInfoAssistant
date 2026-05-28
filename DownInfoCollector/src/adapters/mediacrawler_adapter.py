"""
MediaCrawler MCP 适配器

通过调用 MediaCrawler 的 MCP Server 来爬取社交媒体数据。
支持平台：微博、小红书、抖音、B站、知乎等
"""

import asyncio
import json
import httpx
from datetime import datetime
from typing import AsyncIterator, List, Optional, Dict, Any

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


class MediaCrawlerAdapter(BaseAdapter):
    """
    MediaCrawler MCP 适配器

    通过 HTTP 调用 MediaCrawler 的 MCP Server 来获取社交媒体数据。
    """

    platform = Platform.WEIBO  # 默认平台，可动态切换

    # 平台映射
    PLATFORM_MAP = {
        Platform.WEIBO: "wb",
        Platform.XIAOHONGSHU: "xhs",
        Platform.DOUYIN: "dy",
        Platform.BILIBILI: "bili",
        Platform.ZHIHU: "zhihu",
        Platform.KUAISHOU: "ks",
    }

    def __init__(
        self,
        mcp_endpoint: str = "http://localhost:8000",
        config: Optional[Dict[str, Any]] = None
    ):
        """
        初始化适配器

        Args:
            mcp_endpoint: MediaCrawler MCP Server 地址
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
                print(f"[MediaCrawler] MCP Server 连接成功: {self.mcp_endpoint}")
                self._initialized = True
            else:
                print(f"[MediaCrawler] MCP Server 状态异常: {resp.status_code}")
        except Exception as e:
            print(f"[MediaCrawler] 无法连接 MCP Server: {e}")
            print(f"  请确保 MediaCrawler MCP Server 正在运行: {self.mcp_endpoint}")

    async def teardown(self) -> None:
        """关闭连接"""
        await self.client.aclose()
        self._initialized = False

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        """
        执行爬取任务

        Args:
            task: 任务配置

        Yields:
            Article: 爬取到的文章
        """
        task_type = task.task_type
        platform = task.platform

        if task_type == "keyword_search":
            keyword = task.params.get("keyword", "")
            limit = task.params.get("limit", 20)
            articles = await self.search(keyword, platform, limit)
            for article in articles:
                yield article

        elif task_type == "hot_list":
            limit = task.params.get("limit", 50)
            articles = await self.get_hot_list(platform, limit)
            for article in articles:
                yield article

        elif task_type == "account_posts":
            account_id = task.params.get("account_id", "")
            limit = task.params.get("limit", 20)
            articles = await self.get_account_posts(account_id, platform, limit)
            for article in articles:
                yield article

        else:
            raise ValueError(f"Unknown task type: {task_type}")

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
            print(f"[MediaCrawler] MCP 调用失败: {tool_name} - {e}")
            return {"error": str(e)}

    async def search(
        self,
        keyword: str,
        platform: Platform = Platform.WEIBO,
        limit: int = 20
    ) -> List[Article]:
        """
        搜索关键词

        Args:
            keyword: 搜索关键词
            platform: 平台
            limit: 返回数量

        Returns:
            文章列表
        """
        platform_code = self.PLATFORM_MAP.get(platform, "wb")

        result = await self._call_mcp("search_posts", {
            "platform": platform_code,
            "keyword": keyword,
            "limit": limit,
        })

        if "error" in result:
            return []

        articles = []
        for item in result.get("posts", []):
            article = self._parse_post(item, platform)
            if article:
                articles.append(article)

        print(f"[MediaCrawler] 搜索 '{keyword}' 获得 {len(articles)} 条结果")
        return articles

    async def get_hot_list(
        self,
        platform: Platform = Platform.WEIBO,
        limit: int = 50
    ) -> List[Article]:
        """
        获取热门列表

        Args:
            platform: 平台
            limit: 返回数量

        Returns:
            文章列表
        """
        platform_code = self.PLATFORM_MAP.get(platform, "wb")

        result = await self._call_mcp("get_hot_list", {
            "platform": platform_code,
            "limit": limit,
        })

        if "error" in result:
            return []

        articles = []
        for item in result.get("posts", []):
            article = self._parse_post(item, platform)
            if article:
                articles.append(article)

        print(f"[MediaCrawler] 获取热搜 {len(articles)} 条")
        return articles

    async def get_account_posts(
        self,
        account_id: str,
        platform: Platform = Platform.WEIBO,
        limit: int = 20
    ) -> List[Article]:
        """
        获取账号文章

        Args:
            account_id: 账号ID
            platform: 平台
            limit: 返回数量

        Returns:
            文章列表
        """
        platform_code = self.PLATFORM_MAP.get(platform, "wb")

        result = await self._call_mcp("get_user_posts", {
            "platform": platform_code,
            "user_id": account_id,
            "limit": limit,
        })

        if "error" in result:
            return []

        articles = []
        for item in result.get("posts", []):
            article = self._parse_post(item, platform)
            if article:
                articles.append(article)

        print(f"[MediaCrawler] 获取账号 {account_id} 的文章 {len(articles)} 条")
        return articles

    def _parse_post(
        self,
        item: Dict[str, Any],
        platform: Platform
    ) -> Optional[Article]:
        """
        解析帖子数据为 Article

        Args:
            item: 原始帖子数据
            platform: 平台

        Returns:
            Article 对象
        """
        try:
            # 提取字段（根据 MediaCrawler 的数据格式）
            post_id = item.get("note_id") or item.get("aweme_id") or item.get("id", "")
            title = item.get("title", "")
            content = item.get("desc") or item.get("content", "")

            # 微博没有标题，用内容前50字作为标题
            if not title and content:
                title = content[:50] + "..." if len(content) > 50 else content

            # 时间
            create_time = item.get("create_time") or item.get("published_at")
            if isinstance(create_time, int):
                published_at = datetime.fromtimestamp(create_time)
            elif isinstance(create_time, str):
                published_at = datetime.fromisoformat(create_time.replace("Z", "+00:00"))
            else:
                published_at = datetime.now()

            # 作者
            author_name = item.get("nickname") or item.get("user_name", "")

            # URL
            source_url = item.get("url", "")
            if not source_url:
                if platform == Platform.WEIBO:
                    source_url = f"https://weibo.com/{post_id}"

            # 互动数据
            like_count = item.get("liked_count") or item.get("like_count")
            comment_count = item.get("comment_count")
            share_count = item.get("share_count")

            # 图片
            images = item.get("images", [])
            if isinstance(images, str):
                images = json.loads(images) if images else []

            return self._create_article(
                source_id=post_id,
                source_url=source_url,
                title=title,
                content=content,
                published_at=published_at,
                content_type=ContentType.POST,
                author_name=author_name,
                like_count=like_count,
                comment_count=comment_count,
                share_count=share_count,
                images=images,
            )

        except Exception as e:
            print(f"[MediaCrawler] 解析帖子失败: {e}")
            return None


class WeiboAdapter(MediaCrawlerAdapter):
    """微博专用适配器"""

    platform = Platform.WEIBO

    async def get_hot_search(self, limit: int = 50) -> List[Article]:
        """获取微博热搜榜"""
        return await self.get_hot_list(Platform.WEIBO, limit)

    async def search_keyword(self, keyword: str, limit: int = 20) -> List[Article]:
        """搜索微博关键词"""
        return await self.search(keyword, Platform.WEIBO, limit)
