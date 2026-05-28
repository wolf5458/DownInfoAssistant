#!/usr/bin/env python3
"""
定时采集服务

每小时自动采集行业数据。
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.collect import ProductionCollector
from src.storage.repository import SQLiteStorage


async def scheduled_collect():
    """定时采集任务"""
    print(f'\n{"="*60}')
    print(f'定时采集 - {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    print(f'{"="*60}')

    collector = ProductionCollector(use_ai=True)

    # 采集
    articles = await collector.collect_all()

    # AI处理
    passed, filtered = collector.process_with_ai(articles)

    # 保存
    collector.save(passed)

    # 清理低质量数据
    storage = SQLiteStorage('data/collector.db')
    import sqlite3
    conn = sqlite3.connect('data/collector.db')
    c = conn.cursor()
    c.execute('DELETE FROM articles WHERE relevance_score < 0.3')
    conn.commit()
    conn.close()

    # 报告
    collector.report()


async def main():
    """主循环"""
    import argparse

    parser = argparse.ArgumentParser(description='定时采集服务')
    parser.add_argument('--once', action='store_true', help='运行一次后退出')
    parser.add_argument('--interval', type=int, default=60, help='采集间隔（分钟）')
    args = parser.parse_args()

    if args.once:
        await scheduled_collect()
        return

    print(f'定时采集服务启动，间隔: {args.interval} 分钟')
    print('按 Ctrl+C 停止')

    while True:
        try:
            await scheduled_collect()
            print(f'\n下次采集: {args.interval} 分钟后')
            await asyncio.sleep(args.interval * 60)
        except KeyboardInterrupt:
            print('\n服务已停止')
            break
        except Exception as e:
            print(f'\n采集出错: {e}')
            print('5分钟后重试...')
            await asyncio.sleep(300)


if __name__ == '__main__':
    asyncio.run(main())
