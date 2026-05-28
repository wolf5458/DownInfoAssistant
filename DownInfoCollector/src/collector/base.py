"""
适配器基类

所有平台适配器必须继承此类并实现其抽象方法。
"""

from abc import ABC, abstractmethod
from typing import AsyncIterator, List, Optional, Dict, Any
from datetime import datetime

from ..storage.models import Article, CrawlingTask, Platform


class BaseAdapter(ABC):
    """
    适配器基类

    所有平台适配器必须继承此类并实现其抽象方法。
    每个适配器负责一个特定平台的数据采集。
    """

    # 子类必须定义
    platform: Platform = None  # 平台标识

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化适配器

        Args:
            config: 平台特定配置
        """
        self.config = config or {}
        self._initialized = False

    async def setup(self) -> None:
        """
        初始化适配器

        用于执行登录、加载cookies等初始化操作。
        子类可以覆盖此方法。
        """
        self._initialized = True

    async def teardown(self) -> None:
        """
        清理资源

        用于关闭连接、清理临时文件等。
        子类可以覆盖此方法。
        """
        self._initialized = False

    @abstractmethod
    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        """
        执行爬取任务

        这是核心方法，子类必须实现。
        应该使用 async yield 返回文章流。

        Args:
            task: 爬取任务配置

        Yields:
            Article: 爬取到的文章
        """
        pass

    async def search(self, keyword: str, limit: int = 20) -> List[Article]:
        """
        搜索关键词

        可选实现，用于关键词搜索功能。

        Args:
            keyword: 搜索关键词
            limit: 返回数量限制

        Returns:
            文章列表
        """
        raise NotImplementedError(f"{self.__class__.__name__} does not support search")

    async def get_hot_list(self, limit: int = 20) -> List[Article]:
        """
        获取热门列表

        可选实现，用于获取平台热榜/热搜。

        Args:
            limit: 返回数量限制

        Returns:
            文章列表
        """
        raise NotImplementedError(f"{self.__class__.__name__} does not support hot list")

    async def get_account_posts(
        self,
        account_id: str,
        limit: int = 20
    ) -> List[Article]:
        """
        获取账号文章

        可选实现，用于获取特定账号的文章。

        Args:
            account_id: 账号ID
            limit: 返回数量限制

        Returns:
            文章列表
        """
        raise NotImplementedError(f"{self.__class__.__name__} does not support account posts")

    async def extract_article(self, url: str) -> Optional[Article]:
        """
        从URL提取文章

        可选实现，用于从单个URL提取文章内容。

        Args:
            url: 文章URL

        Returns:
            文章对象，失败返回None
        """
        raise NotImplementedError(f"{self.__class__.__name__} does not support URL extraction")

    def _generate_id(self, source_id: str) -> str:
        """
        生成全局唯一ID

        Args:
            source_id: 平台原始ID

        Returns:
            全局唯一ID (platform:source_id)
        """
        return f"{self.platform.value}:{source_id}"

    def _create_article(
        self,
        source_id: str,
        source_url: str,
        title: Optional[str],
        content: str,
        published_at: datetime,
        **kwargs
    ) -> Article:
        """
        创建文章对象的辅助方法

        Args:
            source_id: 平台原始ID
            source_url: 原始链接
            title: 标题
            content: 内容
            published_at: 发布时间
            **kwargs: 其他字段

        Returns:
            Article对象
        """
        # 自动计算 content_hash
        if 'content_hash' not in kwargs:
            from .deduplicator import Deduplicator
            text = f"{title or ''}{content}"
            kwargs['content_hash'] = Deduplicator.compute_hash(text)

        return Article(
            id=self._generate_id(source_id),
            platform=self.platform,
            source_id=source_id,
            source_url=source_url,
            title=title,
            content=content,
            published_at=published_at,
            **kwargs
        )

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(platform={self.platform})"
