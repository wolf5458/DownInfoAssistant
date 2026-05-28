"""
命令行入口
"""

import asyncio
import argparse
from typing import Optional


def main():
    """CLI 主入口"""
    parser = argparse.ArgumentParser(
        description="DownInfoCollector - 羽绒行业信息采集器"
    )
    parser.add_argument(
        "command",
        choices=["run", "init", "status", "crawl"],
        help="命令: run(启动服务), init(初始化), status(状态), crawl(手动爬取)"
    )
    parser.add_argument(
        "--platform",
        "-p",
        help="指定平台 (weibo, wechat, industry)"
    )
    parser.add_argument(
        "--task",
        "-t",
        help="指定任务ID"
    )
    parser.add_argument(
        "--config",
        "-c",
        default="config/settings.yaml",
        help="配置文件路径"
    )

    args = parser.parse_args()

    if args.command == "init":
        print("初始化数据库...")
        from ..storage.repository import SQLiteStorage
        storage = SQLiteStorage()
        print(f"数据库已创建: {storage.db_path}")

    elif args.command == "status":
        print("获取状态...")
        from ..storage.repository import SQLiteStorage
        storage = SQLiteStorage()
        stats = storage.get_stats()
        print(f"总文章数: {stats['total_articles']}")
        print(f"最近24小时: {stats['recent_24h']}")
        print(f"平均相关性: {stats['avg_relevance']}")
        print(f"按平台: {stats['by_platform']}")

    elif args.command == "run":
        print("启动采集服务...")
        # TODO: 启动调度器
        print("调度器功能待实现")

    elif args.command == "crawl":
        if not args.platform:
            print("错误: 请指定平台 (--platform)")
            return
        print(f"手动爬取平台: {args.platform}")
        # TODO: 执行爬取
        print("爬取功能待实现")


if __name__ == "__main__":
    main()
