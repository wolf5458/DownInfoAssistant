"""
AI增强采集处理器

结合关键词匹配和AI分析，提供：
- 智能相关性评分（AI + 关键词混合）
- 自动摘要生成
- 内容分类
- 关键词提取

使用 StepFun API (httpx + 4秒间隔 + 重试机制)
"""

import asyncio
from typing import List, Optional
from datetime import datetime

from ..storage.models import Article
from ..collector.relevance_filter import RelevanceFilter
from ..ai.service import get_ai_service


class AIEnhancedProcessor:
    """
    AI增强处理器

    结合关键词匹配和AI分析，提供智能内容处理。
    """

    def __init__(self, use_ai: bool = True):
        """
        初始化处理器

        Args:
            use_ai: 是否启用AI增强
        """
        self.use_ai = use_ai

        # 关键词过滤器（作为基础评分）
        self.keyword_filter = RelevanceFilter()

        # AI服务
        self._ai_service = None

    def _get_ai_service(self):
        """懒加载AI服务"""
        if self._ai_service is None and self.use_ai:
            try:
                self._ai_service = get_ai_service()
            except Exception as e:
                print(f"[AIProcessor] AI服务初始化失败: {e}")
        return self._ai_service

    def process(self, article: Article) -> Article:
        """
        处理单篇文章

        Args:
            article: 文章对象

        Returns:
            处理后的文章（原地修改）
        """
        # 1. 关键词评分（始终执行，作为基础）
        keyword_score = self.keyword_filter.score(article)

        # 2. AI增强处理
        if self.use_ai:
            ai_service = self._get_ai_service()
            if ai_service:
                try:
                    # 使用AI综合分析
                    analysis = ai_service.analyze_hot_topic(
                        article.title or "",
                        article.content
                    )

                    # 处理AI结果
                    if analysis.get("summary"):
                        article.summary = analysis["summary"]

                    if analysis.get("relevance_score") is not None:
                        ai_score = analysis["relevance_score"]
                        # 混合评分：关键词和AI各占权重
                        article.relevance_score = round(keyword_score * 0.4 + ai_score * 0.6, 2)
                    else:
                        article.relevance_score = keyword_score

                    if analysis.get("category"):
                        if article.categories is None:
                            article.categories = []
                        if analysis["category"] not in article.categories:
                            article.categories.append(analysis["category"])

                    if analysis.get("keywords"):
                        if article.keywords is None:
                            article.keywords = []
                        for kw in analysis["keywords"]:
                            if kw and kw not in article.keywords:
                                article.keywords.append(kw)

                except Exception as e:
                    print(f"[AIProcessor] AI处理失败: {e}")
                    article.relevance_score = keyword_score

        # 3. 如果AI未使用，使用关键词结果
        if not hasattr(article, 'relevance_score') or article.relevance_score is None:
            article.relevance_score = keyword_score

        if not article.categories:
            article.categories = self.keyword_filter.classify(article)

        if not article.keywords:
            article.keywords = self.keyword_filter.extract_keywords(article)

        return article

    def process_batch(
        self,
        articles: List[Article],
        min_score: float = 0.2,
    ) -> tuple:
        """
        批量处理文章

        Args:
            articles: 文章列表
            min_score: 最低相关性分数

        Returns:
            (通过的文章列表, 被过滤的文章列表)
        """
        passed = []
        filtered = []

        for i, article in enumerate(articles):
            # 处理文章
            self.process(article)

            # 检查分数
            if article.relevance_score >= min_score:
                passed.append(article)
            else:
                filtered.append(article)

            # 进度提示
            if (i + 1) % 10 == 0:
                print(f"[AIProcessor] 已处理 {i + 1}/{len(articles)} 篇文章")

        return passed, filtered

    def get_stats(self) -> dict:
        """获取处理统计"""
        stats = {
            "ai_enabled": self.use_ai,
        }

        if self._ai_service:
            stats["ai_stats"] = self._ai_service.get_stats()

        return stats


# 便捷函数
def process_with_ai(article: Article, use_ai: bool = True) -> Article:
    """使用AI处理单篇文章"""
    processor = AIEnhancedProcessor(use_ai=use_ai)
    return processor.process(article)
