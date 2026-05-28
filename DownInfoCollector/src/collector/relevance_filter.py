"""
相关性过滤器

基于关键词匹配计算文章与羽绒行业的相关性分数。
支持可选的AI增强评分。
"""

import re
from typing import List, Dict, Set, Optional, Tuple
from datetime import datetime

from ..storage.models import Article, INDUSTRY_KEYWORDS, FILTER_WORDS


class RelevanceFilter:
    """
    相关性过滤器

    基于关键词匹配计算文章与羽绒行业的相关性分数，
    并进行自动分类。
    """

    def __init__(
        self,
        keywords: Optional[Dict[str, List[str]]] = None,
        filter_words: Optional[List[str]] = None,
        min_score: float = 0.2,
        use_ai: bool = False,
    ):
        """
        初始化过滤器

        Args:
            keywords: 关键词库，格式为 {"primary": [...], "secondary": [...], ...}
            filter_words: 过滤词列表
            min_score: 最低相关性分数阈值
            use_ai: 是否启用AI增强评分
        """
        self.keywords = keywords or INDUSTRY_KEYWORDS
        self.filter_words = set(filter_words or FILTER_WORDS)
        self.min_score = min_score
        self.use_ai = use_ai
        self._ai_service = None

        # 预编译关键词（用于快速匹配）
        self._primary_keywords = set(self.keywords.get("primary", []))
        self._secondary_keywords = set(self.keywords.get("secondary", []))
        self._market_keywords = set(self.keywords.get("market", []))
        self._brand_keywords = set(self.keywords.get("brands", []))
        self._news_keywords = set(self.keywords.get("news", []))

        # 所有关键词（用于计算分数）
        self._all_keywords = (
            self._primary_keywords |
            self._secondary_keywords |
            self._market_keywords |
            self._brand_keywords |
            self._news_keywords
        )

    def score(self, article: Article) -> float:
        """
        计算文章的相关性分数

        分数计算规则：
        - 主关键词命中：每个 +0.30 (核心行业词)
        - 次关键词命中：每个 +0.15 (相关产品词)
        - 市场关键词命中：每个 +0.20 (市场词)
        - 品牌关键词命中：每个 +0.25 (品牌词)
        - 新闻关键词命中：每个 +0.10 (行业新闻词)
        - 最高分为 1.0

        Args:
            article: 文章对象

        Returns:
            相关性分数 (0-1)
        """
        text = f"{article.title or ''} {article.content}"

        # 统计各类关键词命中数
        primary_hits = sum(1 for kw in self._primary_keywords if kw.lower() in text.lower())
        secondary_hits = sum(1 for kw in self._secondary_keywords if kw.lower() in text.lower())
        market_hits = sum(1 for kw in self._market_keywords if kw.lower() in text.lower())
        brand_hits = sum(1 for kw in self._brand_keywords if kw.lower() in text.lower())
        news_hits = sum(1 for kw in self._news_keywords if kw.lower() in text.lower())

        # 计算分数
        score = (
            primary_hits * 0.30 +
            secondary_hits * 0.15 +
            market_hits * 0.20 +
            brand_hits * 0.25 +
            news_hits * 0.10
        )

        # 限制在 [0, 1] 范围内
        return min(1.0, max(0.0, score))

    def should_filter(self, article: Article) -> bool:
        """
        检查文章是否应该被过滤

        如果标题包含过滤词，则应该过滤。

        Args:
            article: 文章对象

        Returns:
            是否应该过滤
        """
        title = article.title or ""
        for word in self.filter_words:
            if word in title:
                return True
        return False

    def classify(self, article: Article) -> List[str]:
        """
        自动分类文章

        分类规则：
        - 包含价格/行情/走势 → market (市场行情)
        - 包含技术/工艺/标准 → technology (技术动态)
        - 包含公司/企业/品牌 → company (企业新闻)
        - 包含消费者/测评/推荐 → consumer (消费趋势)

        Args:
            article: 文章对象

        Returns:
            分类标签列表
        """
        categories = []
        text = f"{article.title or ''} {article.content}"

        # 市场行情
        market_patterns = ["价格", "行情", "走势", "采购", "供应链", "出口", "进口"]
        if any(p in text for p in market_patterns):
            categories.append("market")

        # 技术动态
        tech_patterns = ["技术", "工艺", "标准", "检测", "认证", "RDS", "GB/T"]
        if any(p in text for p in tech_patterns):
            categories.append("technology")

        # 企业新闻
        company_patterns = ["公司", "企业", "品牌", "集团", "工厂", "生产"]
        if any(p in text for p in company_patterns):
            categories.append("company")

        # 消费趋势
        consumer_patterns = ["消费者", "测评", "推荐", "选购", "体验", "评价"]
        if any(p in text for p in consumer_patterns):
            categories.append("consumer")

        return categories

    def extract_keywords(self, article: Article) -> List[str]:
        """
        提取文章命中的关键词

        Args:
            article: 文章对象

        Returns:
            命中的关键词列表
        """
        text = f"{article.title or ''} {article.content}"
        matched = []

        for keyword in self._all_keywords:
            if keyword in text:
                matched.append(keyword)

        return matched

    def process(self, article: Article, ai_enhance: bool = False) -> Article:
        """
        处理文章：计算分数、分类、提取关键词

        Args:
            article: 文章对象
            ai_enhance: 是否使用AI增强（生成摘要、智能评分）

        Returns:
            处理后的文章对象（原地修改）
        """
        # 计算相关性分数（关键词匹配）
        keyword_score = self.score(article)

        # AI增强处理
        if ai_enhance or self.use_ai:
            try:
                if self._ai_service is None:
                    from ..ai.service import get_ai_service
                    self._ai_service = get_ai_service()

                # 使用AI综合分析
                analysis = self._ai_service.analyze_hot_topic(
                    article.title or "",
                    article.content
                )

                # AI评分与关键词评分取平均
                ai_score = analysis.get("relevance_score")
                if ai_score is not None:
                    article.relevance_score = round((keyword_score + ai_score) / 2, 2)
                else:
                    article.relevance_score = keyword_score

                # AI生成的摘要
                if analysis.get("summary"):
                    article.summary = analysis["summary"]

                # AI分类
                if analysis.get("category"):
                    if article.categories is None:
                        article.categories = []
                    if analysis["category"] not in article.categories:
                        article.categories.append(analysis["category"])

                # AI关键词
                if analysis.get("keywords"):
                    if article.keywords is None:
                        article.keywords = []
                    for kw in analysis["keywords"]:
                        if kw not in article.keywords:
                            article.keywords.append(kw)

            except Exception as e:
                print(f"[RelevanceFilter] AI增强失败: {e}")
                article.relevance_score = keyword_score
        else:
            article.relevance_score = keyword_score

        # 自动分类（如果还没有）
        if not article.categories:
            article.categories = self.classify(article)

        # 提取关键词（如果还没有）
        if not article.keywords:
            article.keywords = self.extract_keywords(article)

        return article

    def filter_and_process(
        self,
        articles: List[Article],
        min_score: Optional[float] = None,
    ) -> Tuple[List[Article], List[Article]]:
        """
        过滤并处理文章列表

        Args:
            articles: 文章列表
            min_score: 最低分数阈值（默认使用初始化时的值）

        Returns:
            (通过的文章列表, 被过滤的文章列表)
        """
        min_score = min_score or self.min_score
        passed = []
        filtered = []

        for article in articles:
            # 先检查过滤词
            if self.should_filter(article):
                filtered.append(article)
                continue

            # 处理文章
            self.process(article)

            # 检查相关性分数
            if article.relevance_score >= min_score:
                passed.append(article)
            else:
                filtered.append(article)

        return passed, filtered

    def get_stats(self, articles: List[Article]) -> Dict:
        """
        统计文章分布

        Args:
            articles: 文章列表

        Returns:
            统计信息
        """
        if not articles:
            return {
                "total": 0,
                "avg_score": 0.0,
                "by_category": {},
                "by_platform": {},
            }

        total = len(articles)
        avg_score = sum(a.relevance_score for a in articles) / total

        # 按分类统计
        by_category: Dict[str, int] = {}
        for article in articles:
            for cat in article.categories:
                by_category[cat] = by_category.get(cat, 0) + 1

        # 按平台统计
        by_platform: Dict[str, int] = {}
        for article in articles:
            platform = article.platform.value
            by_platform[platform] = by_platform.get(platform, 0) + 1

        return {
            "total": total,
            "avg_score": round(avg_score, 3),
            "by_category": by_category,
            "by_platform": by_platform,
        }
