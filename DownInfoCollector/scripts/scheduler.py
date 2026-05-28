"""
定时采集调度器

支持：
- 行业网站：每2小时
- 多平台热榜：每30分钟
- 新闻内容提取：手动触发或每天

使用方法:
    python scripts/scheduler.py          # 启动定时调度
    python scripts/scheduler.py --once   # 单次执行
"""

import asyncio
import argparse
import sys
import signal
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


async def run_collection(mode: str = 'full'):
    """
    执行采集任务

    Args:
        mode: full(全部), quick(快速), industry_only(仅行业)
    """
    from scripts.multi_source_collect import MultiSourceCollector
    from src.collector.ai_processor import AIEnhancedProcessor
    from src.storage.models import Platform

    collector = MultiSourceCollector()
    ai_processor = AIEnhancedProcessor(use_ai=True)

    print(f'\n{"="*60}')
    print(f'采集任务启动 - {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} - 模式: {mode}')
    print(f'{"="*60}')

    # 采集
    articles = await collector.collect_all()

    if not articles:
        print('未采集到任何文章')
        return

    # 过滤
    if mode == 'quick':
        filtered = collector.filter_by_relevance(articles, min_score=0.3)
    elif mode == 'industry_only':
        filtered = [a for a in articles if a.platform == Platform.INDUSTRY_SITE]
    else:
        # AI 处理
        industry = [a for a in articles if a.platform == Platform.INDUSTRY_SITE]
        others = [a for a in articles if a.platform != Platform.INDUSTRY_SITE]

        # 行业文章直接通过
        # 其他文章关键词初筛
        candidates = [a for a in others if a.relevance_score and a.relevance_score >= 0.15]

        # AI 精筛
        to_process = industry + candidates
        if to_process:
            passed, _ = ai_processor.process_batch(to_process, min_score=0.3)
            filtered = passed
        else:
            filtered = industry

    # 保存
    saved = collector.save(filtered)
    print(f'\n保存 {saved}/{len(filtered)} 条')

    # 报告
    collector.report()

    return saved


async def schedule_loop():
    """定时调度循环"""
    import time

    intervals = {
        'industry': 2 * 60 * 60,      # 行业网站: 2小时
        'hotlist': 30 * 60,            # 热榜: 30分钟
    }

    print('定时调度器启动')
    print(f'  行业网站: 每{intervals["industry"]//60}分钟')
    print(f'  热榜: 每{intervals["hotlist"]//60}分钟')
    print('  按 Ctrl+C 停止')

    last_industry = 0
    last_hotlist = 0

    while True:
        now = time.time()

        # 行业网站采集
        if now - last_industry >= intervals['industry']:
            print('\n>>> 行业网站采集 <<<')
            await run_collection('industry_only')
            last_industry = now

        # 热榜采集
        if now - last_hotlist >= intervals['hotlist']:
            print('\n>>> 热榜采集 <<<')
            await run_collection('quick')
            last_hotlist = now

        # 等待1分钟再检查
        await asyncio.sleep(60)


async def main():
    parser = argparse.ArgumentParser(description='定时采集调度器')
    parser.add_argument('--once', action='store_true', help='单次执行')
    parser.add_argument('--mode', default='full', choices=['full', 'quick', 'industry_only'], help='采集模式')
    args = parser.parse_args()

    if args.once:
        await run_collection(args.mode)
    else:
        try:
            await schedule_loop()
        except KeyboardInterrupt:
            print('\n调度器已停止')


if __name__ == '__main__':
    asyncio.run(main())
