"""
去重器

基于内容哈希的去重逻辑。
"""

import hashlib
from typing import Set, Optional, List
from datetime import datetime

from ..storage.models import Article
from ..storage.repository import SQLiteStorage


class Deduplicator:
    """
    去重器

    基于内容哈希进行去重，支持内存缓存和数据库持久化。
    """

    def __init__(
        self,
        storage: Optional[SQLiteStorage] = None,
        use_memory_cache: bool = True,
    ):
        """
        初始化去重器

        Args:
            storage: 存储实例（用于数据库去重）
            use_memory_cache: 是否使用内存缓存
        """
        self.storage = storage
        self.use_memory_cache = use_memory_cache
        self._memory_cache: Set[str] = set()

    @staticmethod
    def compute_hash(text: str) -> str:
        """
        计算文本的SHA256哈希

        Args:
            text: 待哈希的文本

        Returns:
            32位哈希字符串
        """
        return hashlib.sha256(text.encode('utf-8')).hexdigest()[:32]

    @staticmethod
    def compute_article_hash(article: Article) -> str:
        """
        计算文章的内容哈希

        使用标题+内容进行哈希计算。

        Args:
            article: 文章对象

        Returns:
            哈希字符串
        """
        text = f"{article.title or ''}{article.content}"
        return Deduplicator.compute_hash(text)

    def exists(self, content_hash: str) -> bool:
        """
        检查内容是否已存在

        Args:
            content_hash: 内容哈希

        Returns:
            是否已存在
        """
        # 先检查内存缓存
        if self.use_memory_cache and content_hash in self._memory_cache:
            return True

        # 再检查数据库
        if self.storage and self.storage.exists_by_hash(content_hash):
            # 如果数据库中存在，也加入内存缓存
            if self.use_memory_cache:
                self._memory_cache.add(content_hash)
            return True

        return False

    def is_duplicate(self, article: Article) -> bool:
        """
        检查文章是否重复

        Args:
            article: 文章对象

        Returns:
            是否重复
        """
        # 使用文章已有的hash或重新计算
        content_hash = article.content_hash or self.compute_article_hash(article)
        return self.exists(content_hash)

    def add(self, content_hash: str) -> None:
        """
        添加哈希到缓存

        Args:
            content_hash: 内容哈希
        """
        if self.use_memory_cache:
            self._memory_cache.add(content_hash)

    def add_article(self, article: Article) -> None:
        """
        添加文章到缓存

        Args:
            article: 文章对象
        """
        content_hash = article.content_hash or self.compute_article_hash(article)
        self.add(content_hash)

    def filter_duplicates(self, articles: List[Article]) -> tuple[List[Article], List[Article]]:
        """
        过滤重复文章

        Args:
            articles: 文章列表

        Returns:
            (非重复文章列表, 重复文章列表)
        """
        unique = []
        duplicates = []

        for article in articles:
            if self.is_duplicate(article):
                duplicates.append(article)
            else:
                unique.append(article)
                self.add_article(article)

        return unique, duplicates

    def clear_memory_cache(self) -> None:
        """清空内存缓存"""
        self._memory_cache.clear()

    def get_cache_size(self) -> int:
        """获取内存缓存大小"""
        return len(self._memory_cache)
