#!/usr/bin/env python3
"""
统一采集器 - 运行所有数据源采集

整合：
- 行业网站（羽绒金网等）
- 微博热搜
- RSS订阅
- 更多...

使用方式：
    python3 scripts/run_collector.py           # 运行所有
    python3 scripts/run_collector.py --weibo   # 只运行微博
    python3 scripts/run_collector.py --industry # 只运行行业网站
"""

import asyncio
import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.storage.repository import SQLiteStorage
from src.collector.relevance_filter import RelevanceFilter
from src.collector.ai_processor import AIEnhancedProcessor
from src.adapters.industry_adapter import IndustryAdapter
from src.adapters.weibo_hot_adapter import WeiboHotAdapter
from src.adapters.rss_adapter import RSSAdapter
from src.adapters.newsnow_adapter import NewsNowAdapter
from src.adapters.industry_news_adapter import IndustryNewsAdapter
from src.adapters.wechat_adapter import WeChatArticleExtractor


class UnifiedCollector:
    """统一采集器"""

    def __init__(self, db_path: str = "data/collector.db", use_ai: bool = True):
        self.storage = SQLiteStorage(db_path)
        self.relevance_filter = RelevanceFilter()
        self.ai_processor = AIEnhancedProcessor(use_ai=use_ai)

        # 适配器
        self.industry_adapter = IndustryAdapter()
        self.weibo_adapter = WeiboHotAdapter()
        self.rss_adapter = RSSAdapter()
        self.newsnow_adapter = NewsNowAdapter()
        self.industry_news_adapter = IndustryNewsAdapter()
        self.wechat_adapter = WeChatArticleExtractor()

    async def run_all(self) -> dict:
        """运行所有采集"""
        print("=" * 60)
        print(f"统一采集器 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 60)

        results = {
            "industry": await self.run_industry(),
            "industry_news": await self.run_industry_news(),
            "newsnow": await self.run_newsnow(),
            "weibo": await self.run_weibo(),
            "wechat": await self.run_wechat(),
            "rss": await self.run_rss(),
        }

        # 汇总统计
        stats = self.storage.get_stats()
        print("\n" + "=" * 60)
        print("采集完成汇总")
        print("=" * 60)
        print(f"总文章数: {stats['total_articles']}")
        print(f"最近24小时: {stats['recent_24h']}")
        print(f"平均相关性: {stats['avg_relevance']}")
        print(f"按平台: {stats['by_platform']}")

        return results

    async def run_industry(self) -> dict:
        """运行行业网站采集"""
        print("\n[行业网站] 开始采集...")

        class Task:
            params = {'site': 'cn_down'}

        articles = []
        async for article in self.industry_adapter.crawl(Task()):
            articles.append(article)

        # 处理
        for article in articles:
            self.relevance_filter.process(article)

        # 保存
        saved = self.storage.save_articles(articles)

        print(f"[行业网站] 采集 {len(articles)} 条, 保存 {saved} 条")
        return {"found": len(articles), "saved": saved}

    async def run_weibo(self) -> dict:
        """运行微博热搜采集"""
        print("\n[微博热搜] 开始采集...")

        class Task:
            params = {'limit': 50}

        articles = []
        async for article in self.weibo_adapter.crawl(Task()):
            articles.append(article)

        # AI增强处理
        passed, filtered = self.ai_processor.process_batch(articles, min_score=0.2)

        # 保存
        saved = self.storage.save_articles(passed)

        # 显示相关内容
        relevant = [a for a in passed if a.relevance_score >= 0.3]
        if relevant:
            print(f"[微博热搜] 发现 {len(relevant)} 条相关内容:")
            for a in relevant[:5]:
                summary = f" - {a.summary[:30]}..." if a.summary else ""
                print(f"  [{a.relevance_score:.2f}] {a.title[:40]}{summary}")

        print(f"[微博热搜] 采集 {len(articles)} 条, 相关 {len(passed)} 条, 保存 {saved} 条")
        return {"found": len(articles), "saved": saved, "relevant": len(relevant)}

    async def run_rss(self) -> dict:
        """运行RSS采集"""
        print("\n[RSS订阅] 开始采集...")

        # 暂时跳过，因为没有可用的RSS源
        print("[RSS订阅] 暂无可用的RSS源，跳过")
        return {"found": 0, "saved": 0}

    async def run_newsnow(self) -> dict:
        """运行NewsNow多平台热榜采集"""
        print("\n[NewsNow热榜] 开始采集...")

        # 采集主要平台
        platforms = ['weibo', 'zhihu', 'toutiao', 'bilibili', 'douyin']

        class Task:
            params = {'platforms': platforms}

        articles = []
        async for article in self.newsnow_adapter.crawl(Task()):
            articles.append(article)

        # 处理
        for article in articles:
            self.relevance_filter.process(article)

        # 保存
        saved = self.storage.save_articles(articles)

        # 显示相关内容
        relevant = [a for a in articles if a.relevance_score >= 0.3]
        if relevant:
            print(f"[NewsNow热榜] 发现 {len(relevant)} 条相关内容:")
            for a in relevant[:5]:
                print(f"  [{a.relevance_score:.2f}] {a.title}")

        print(f"[NewsNow热榜] 采集 {len(articles)} 条, 保存 {saved} 条")
        return {"found": len(articles), "saved": saved, "relevant": len(relevant)}

    async def run_industry_news(self) -> dict:
        """运行行业新闻采集"""
        print("\n[行业新闻] 开始采集...")

        sources = ['cn_down', 'texnet']  # 羽绒金网 + 中国纺织网

        class Task:
            params = {'sources': sources}

        articles = []
        async for article in self.industry_news_adapter.crawl(Task()):
            articles.append(article)

        # 处理
        for article in articles:
            self.relevance_filter.process(article)

        # 保存
        saved = self.storage.save_articles(articles)

        print(f"[行业新闻] 采集 {len(articles)} 条, 保存 {saved} 条")
        return {"found": len(articles), "saved": saved}

    async def run_wechat(self) -> dict:
        """运行微信文章提取"""
        print("\n[微信文章] 检查待提取URL...")

        # 从配置或数据库获取待提取的微信文章URL
        # 目前跳过，需要手动添加URL
        print("[微信文章] 暂无待提取URL，跳过")
        return {"found": 0, "saved": 0}

    async def run_scheduler(self, interval_minutes: int = 30):
        """
        运行定时调度

        Args:
            interval_minutes: 采集间隔（分钟）
        """
        print(f"\n启动定时调度，每 {interval_minutes} 分钟采集一次...")
        print("按 Ctrl+C 停止\n")

        while True:
            try:
                await self.run_all()
                print(f"\n下次采集时间: {interval_minutes} 分钟后")
                await asyncio.sleep(interval_minutes * 60)
            except KeyboardInterrupt:
                print("\n停止调度")
                break
            except Exception as e:
                print(f"\n采集出错: {e}")
                print(f"等待 {interval_minutes} 分钟后重试...")
                await asyncio.sleep(interval_minutes * 60)


async def main():
    parser = argparse.ArgumentParser(description="统一采集器")
    parser.add_argument("--industry", action="store_true", help="只运行行业网站")
    parser.add_argument("--weibo", action="store_true", help="只运行微博热搜")
    parser.add_argument("--rss", action="store_true", help="只运行RSS")
    parser.add_argument("--schedule", type=int, help="启动定时调度（指定间隔分钟数）")

    args = parser.parse_args()

    collector = UnifiedCollector()

    if args.schedule:
        await collector.run_scheduler(args.schedule)
    elif args.industry:
        await collector.run_industry()
    elif args.weibo:
        await collector.run_weibo()
    elif args.rss:
        await collector.run_rss()
    else:
        await collector.run_all()


if __name__ == "__main__":
    asyncio.run(main())
