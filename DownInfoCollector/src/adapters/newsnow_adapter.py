"""
NewsNow 热榜适配器

使用 NewsNow API 获取多平台热榜数据。
支持：微博、知乎、抖音、B站、今日头条、百度贴吧等

API地址: https://newsnow.busiyi.world/api/s
"""

import asyncio
import json
import urllib.request
from datetime import datetime
from typing import AsyncIterator, List, Optional, Dict, Any

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


class NewsNowAdapter(BaseAdapter):
    """
    NewsNow 热榜适配器

    使用 NewsNow API 获取多平台热榜数据。
    无需登录，数据丰富，更新及时。
    """

    platform = Platform.HOTLIST

    # API地址
    API_URL = "https://newsnow.busiyi.world/api/s"

    # 支持的平台ID映射
    PLATFORM_IDS = {
        # 社交媒体
        "weibo": "weibo",           # 微博热搜
        "zhihu": "zhihu",           # 知乎热榜
        "douyin": "douyin",         # 抖音热点
        "bilibili": "bilibili",     # B站热门
        "tieba": "tieba",           # 百度贴吧
        "toutiao": "toutiao",       # 今日头条

        # 新闻媒体
        "baidu": "baidu",           # 百度热搜
        "netease": "netease",       # 网易新闻
        "sina": "sina",             # 新浪新闻
        "tencent": "tencent",       # 腾讯新闻
        "ifeng": "ifeng",           # 凤凰新闻

        # 科技
        "github": "github",         # GitHub趋势
        "hackernews": "hackernews", # Hacker News
        "producthunt": "producthunt", # Product Hunt

        # 财经
        "cls": "cls",               # 财联社
        "wallstreet": "wallstreet", # 华尔街见闻
    }

    # 平台名称映射
    PLATFORM_NAMES = {
        "weibo": "微博热搜",
        "zhihu": "知乎热榜",
        "douyin": "抖音热点",
        "bilibili": "B站热门",
        "tieba": "百度贴吧",
        "toutiao": "今日头条",
        "baidu": "百度热搜",
        "netease": "网易新闻",
        "sina": "新浪新闻",
        "tencent": "腾讯新闻",
        "ifeng": "凤凰新闻",
        "github": "GitHub趋势",
        "hackernews": "Hacker News",
        "producthunt": "Product Hunt",
        "cls": "财联社",
        "wallstreet": "华尔街见闻",
    }

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/plain, */*",
        }

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        """
        执行爬取任务

        Args:
            task: 任务配置，params 可包含 "platforms" 列表

        Yields:
            Article: 爬取到的文章
        """
        platforms = task.params.get("platforms", list(self.PLATFORM_IDS.keys()))

        for platform in platforms:
            try:
                articles = await self.fetch_platform(platform)
                for article in articles:
                    yield article
                await asyncio.sleep(0.5)  # 避免请求过快
            except Exception as e:
                print(f"[NewsNow] 获取 {platform} 失败: {e}")

    async def fetch_platform(self, platform: str) -> List[Article]:
        """
        获取单个平台的热榜

        Args:
            platform: 平台ID

        Returns:
            文章列表
        """
        platform_id = self.PLATFORM_IDS.get(platform)
        if not platform_id:
            print(f"[NewsNow] 未知平台: {platform}")
            return []

        try:
            url = f"{self.API_URL}?id={platform_id}&latest"
            req = urllib.request.Request(url, headers=self.headers, method="GET")

            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            if data.get("status") not in ["success", "cache"]:
                print(f"[NewsNow] {platform} 返回异常: {data.get('status')}")
                return []

            items = data.get("items", [])
            articles = []

            for i, item in enumerate(items):
                article = self._parse_item(item, platform, i + 1)
                if article:
                    articles.append(article)

            print(f"[NewsNow] {self.PLATFORM_NAMES.get(platform, platform)} -> {len(articles)} 条")
            return articles

        except Exception as e:
            print(f"[NewsNow] 请求 {platform} 失败: {e}")
            return []

    def _parse_item(self, item: Dict, platform: str, rank: int) -> Optional[Article]:
        """
        解析热榜条目

        Args:
            item: 原始数据
            platform: 平台ID
            rank: 排名

        Returns:
            Article对象
        """
        try:
            title = item.get("title")
            if not title or isinstance(title, float):
                return None

            title = str(title).strip()
            url = item.get("url", "")
            mobile_url = item.get("mobileUrl", "")

            # 使用移动端URL（如果有）
            source_url = mobile_url or url

            # 构建内容
            platform_name = self.PLATFORM_NAMES.get(platform, platform)
            content = f"{platform_name}第{rank}名：{title}"

            # 确定平台枚举
            platform_enum = self._get_platform_enum(platform)

            # 生成ID
            import hashlib
            source_id = hashlib.md5(f"{platform}{title}".encode()).hexdigest()[:12]

            return Article(
                id=f"hotlist:{platform}_{source_id}",
                platform=platform_enum,
                source_id=f"{platform}_{source_id}",
                source_url=source_url,
                title=title,
                content=content,
                published_at=datetime.now(),
                content_type=ContentType.POST,
                content_hash=hashlib.sha256(title.encode()).hexdigest()[:32],
            )

        except Exception as e:
            return None

    def _get_platform_enum(self, platform: str) -> Platform:
        """将平台ID映射到Platform枚举"""
        mapping = {
            "weibo": Platform.WEIBO,
            "zhihu": Platform.ZHIHU,
            "douyin": Platform.DOUYIN,
            "bilibili": Platform.BILIBILI,
            "toutiao": Platform.TOUTIAO,
        }
        return mapping.get(platform, Platform.HOTLIST)

    async def fetch_all_platforms(self) -> Dict[str, List[Article]]:
        """
        获取所有平台的热榜

        Returns:
            按平台分组的文章字典
        """
        results = {}
        for platform in self.PLATFORM_IDS.keys():
            articles = await self.fetch_platform(platform)
            results[platform] = articles
            await asyncio.sleep(0.5)
        return results
