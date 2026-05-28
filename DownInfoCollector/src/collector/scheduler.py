"""
调度器

使用 APScheduler 实现定时任务调度。
"""

import asyncio
from datetime import datetime
from typing import Dict, List, Optional, Callable, Any
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from ..storage.models import CrawlingTask, CrawlingLog, Platform
from ..storage.repository import SQLiteStorage
from ..collector.deduplicator import Deduplicator
from ..collector.relevance_filter import RelevanceFilter


class CollectorScheduler:
    """
    采集调度器

    管理所有平台的定时爬取任务。
    """

    def __init__(
        self,
        storage: Optional[SQLiteStorage] = None,
        auto_start: bool = True,
    ):
        """
        初始化调度器

        Args:
            storage: 存储实例
            auto_start: 是否自动启动调度器
        """
        self.storage = storage or SQLiteStorage()
        self.scheduler = AsyncIOScheduler()
        self.deduplicator = Deduplicator(storage=self.storage)
        self.relevance_filter = RelevanceFilter()

        # 适配器注册表
        self._adapters: Dict[Platform, Any] = {}

        # 任务回调
        self._on_task_complete: Optional[Callable] = None

        if auto_start:
            self.scheduler.start()

    def register_adapter(self, platform: Platform, adapter: Any) -> None:
        """
        注册平台适配器

        Args:
            platform: 平台标识
            adapter: 适配器实例
        """
        self._adapters[platform] = adapter
        print(f"[Scheduler] 注册适配器: {platform.value}")

    async def setup_default_tasks(self) -> None:
        """
        设置默认的定时任务

        包括：
        - 行业网站：每2小时
        - 微博热搜：每30分钟
        - 微博关键词：每1小时
        """
        # 行业网站爬取
        self.scheduler.add_job(
            self._run_industry_crawl,
            IntervalTrigger(hours=2),
            id="industry_crawl",
            name="行业网站爬取",
            replace_existing=True,
        )
        print("[Scheduler] 添加任务: industry_crawl (每2小时)")

        # 微博热搜（如果适配器已注册）
        if Platform.WEIBO in self._adapters:
            self.scheduler.add_job(
                self._run_weibo_hot,
                IntervalTrigger(minutes=30),
                id="weibo_hot",
                name="微博热搜",
                replace_existing=True,
            )
            print("[Scheduler] 添加任务: weibo_hot (每30分钟)")

            # 微博关键词搜索
            self.scheduler.add_job(
                self._run_weibo_keywords,
                IntervalTrigger(hours=1),
                id="weibo_keywords",
                name="微博关键词",
                replace_existing=True,
            )
            print("[Scheduler] 添加任务: weibo_keywords (每1小时)")

    async def _run_industry_crawl(self) -> None:
        """执行行业网站爬取"""
        log_id = f"industry_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        log = CrawlingLog(
            id=log_id,
            task_id="industry_crawl",
            started_at=datetime.now(),
            status="running",
        )

        try:
            adapter = self._adapters.get(Platform.INDUSTRY_SITE)
            if not adapter:
                print("[Scheduler] 行业网站适配器未注册")
                return

            task = CrawlingTask(
                id="industry_crawl",
                platform=Platform.INDUSTRY_SITE,
                task_type="scheduled",
                params={"site": "cn_down"},
            )

            articles = []
            async for article in adapter.crawl(task):
                articles.append(article)

            # 处理文章
            processed = []
            for article in articles:
                self.relevance_filter.process(article)
                processed.append(article)

            # 去重并保存
            unique, duplicates = self.deduplicator.filter_duplicates(processed)
            saved = self.storage.save_articles(unique)

            log.finish(
                status="success",
                items_found=len(articles),
                items_saved=saved,
                items_duplicated=len(duplicates),
                items_filtered=len(articles) - len(processed),
            )

            print(f"[Scheduler] 行业网站爬取完成: 发现 {len(articles)} 条, 保存 {saved} 条")

        except Exception as e:
            log.finish(status="failed", error_message=str(e))
            print(f"[Scheduler] 行业网站爬取失败: {e}")

        finally:
            self.storage.save_log(log)

    async def _run_weibo_hot(self) -> None:
        """执行微博热搜爬取"""
        # TODO: 实现微博热搜爬取
        print("[Scheduler] 微博热搜爬取待实现")

    async def _run_weibo_keywords(self) -> None:
        """执行微博关键词搜索"""
        # TODO: 实现微博关键词搜索
        print("[Scheduler] 微博关键词搜索待实现")

    def add_custom_task(
        self,
        task_id: str,
        func: Callable,
        trigger: Any,
        **kwargs
    ) -> None:
        """
        添加自定义任务

        Args:
            task_id: 任务ID
            func: 任务函数
            trigger: 触发器
            **kwargs: 其他参数
        """
        self.scheduler.add_job(
            func,
            trigger,
            id=task_id,
            replace_existing=True,
            **kwargs
        )
        print(f"[Scheduler] 添加自定义任务: {task_id}")

    def remove_task(self, task_id: str) -> None:
        """移除任务"""
        self.scheduler.remove_job(task_id)
        print(f"[Scheduler] 移除任务: {task_id}")

    def get_jobs(self) -> List[Dict[str, Any]]:
        """获取所有任务"""
        jobs = []
        for job in self.scheduler.get_jobs():
            jobs.append({
                "id": job.id,
                "name": job.name,
                "next_run": str(job.next_run_time),
                "trigger": str(job.trigger),
            })
        return jobs

    def start(self) -> None:
        """启动调度器"""
        if not self.scheduler.running:
            self.scheduler.start()
            print("[Scheduler] 调度器已启动")

    def stop(self) -> None:
        """停止调度器"""
        if self.scheduler.running:
            self.scheduler.shutdown()
            print("[Scheduler] 调度器已停止")

    def on_task_complete(self, callback: Callable) -> None:
        """设置任务完成回调"""
        self._on_task_complete = callback
