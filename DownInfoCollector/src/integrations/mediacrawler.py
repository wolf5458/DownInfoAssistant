"""
MediaCrawler 集成模块

调用 MediaCrawler 项目进行社交媒体数据采集。
支持：微博、小红书、抖音、B站、知乎等平台的关键词搜索。

注意：MediaCrawler 需要 Chrome 浏览器支持（CDP 模式）。
"""

import os
import sys
import json
import subprocess
import asyncio
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional

# MediaCrawler 项目路径
MEDIACRAWLER_PATH = Path(__file__).parent.parent.parent.parent / "MediaCrawler"


class MediaCrawlerIntegration:
    """
    MediaCrawler 集成

    通过修改配置文件并运行爬虫来获取社交媒体数据。
    需要 Chrome 浏览器开启远程调试端口 (默认 9222)。
    """

    # 平台代码映射
    PLATFORM_CODES = {
        "weibo": "wb",
        "xiaohongshu": "xhs",
        "douyin": "dy",
        "bilibili": "bili",
        "zhihu": "zhihu",
        "kuaishou": "ks",
        "tieba": "tieba",
    }

    def __init__(self):
        if not MEDIACRAWLER_PATH.exists():
            raise FileNotFoundError(
                f"MediaCrawler 项目未找到: {MEDIACRAWLER_PATH}\n"
                "请确保 MediaCrawler 已克隆到 DownInfoAssistant 目录下"
            )

    def search(
        self,
        platform: str,
        keywords: List[str],
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """
        关键词搜索

        Args:
            platform: 平台名称 (weibo, xiaohongshu, douyin, bilibili, zhihu)
            keywords: 关键词列表
            limit: 每个关键词的搜索数量

        Returns:
            搜索结果列表
        """
        platform_code = self.PLATFORM_CODES.get(platform)
        if not platform_code:
            raise ValueError(f"不支持的平台: {platform}")

        results = []

        for keyword in keywords:
            print(f"[MediaCrawler] 搜索 {platform} 关键词: {keyword}")

            try:
                articles = self._run_search(platform_code, keyword, limit)
                results.extend(articles)
            except Exception as e:
                print(f"[MediaCrawler] 搜索失败: {e}")

        return results

    def _run_search(
        self,
        platform_code: str,
        keyword: str,
        limit: int,
    ) -> List[Dict[str, Any]]:
        """
        执行搜索

        通过修改 MediaCrawler 的配置文件，然后运行爬虫。
        """
        # 1. 修改配置文件
        config_file = MEDIACRAWLER_PATH / "config" / "base_config.py"

        if config_file.exists():
            # 读取现有配置
            with open(config_file, "r", encoding="utf-8") as f:
                config_content = f.read()

            # 修改关键配置
            new_config = self._update_config(
                config_content,
                platform=platform_code,
                keyword=keyword,
                limit=limit,
            )

            with open(config_file, "w", encoding="utf-8") as f:
                f.write(new_config)

        # 2. 运行爬虫
        try:
            # 使用 asyncio 运行 MediaCrawler
            result = subprocess.run(
                ["python3", "main.py", "--platform", platform_code, "--lt", "qrcode", "--type", "search"],
                cwd=str(MEDIACRAWLER_PATH),
                capture_output=True,
                text=True,
                timeout=300,  # 5分钟超时
            )

            if result.returncode != 0:
                print(f"[MediaCrawler] 运行失败: {result.stderr}")
                return []

        except subprocess.TimeoutExpired:
            print("[MediaCrawler] 运行超时")
            return []
        except Exception as e:
            print(f"[MediaCrawler] 运行异常: {e}")
            return []

        # 3. 读取输出文件
        return self._read_output(platform_code, keyword)

    def _update_config(
        self,
        config_content: str,
        platform: str,
        keyword: str,
        limit: int,
    ) -> str:
        """更新配置文件"""
        import re

        # 更新 PLATFORM
        config_content = re.sub(
            r'PLATFORM = "[^"]*"',
            f'PLATFORM = "{platform}"',
            config_content,
        )

        # 更新 KEYWORDS
        config_content = re.sub(
            r'KEYWORDS = "[^"]*"',
            f'KEYWORDS = "{keyword}"',
            config_content,
        )

        # 更新 CRAWLER_MAX_NOTES_COUNT
        config_content = re.sub(
            r'CRAWLER_MAX_NOTES_COUNT = \d+',
            f'CRAWLER_MAX_NOTES_COUNT = {limit}',
            config_content,
        )

        return config_content

    def _read_output(self, platform: str, keyword: str) -> List[Dict[str, Any]]:
        """读取爬虫输出"""
        data_dir = MEDIACRAWLER_PATH / "data" / platform

        if not data_dir.exists():
            print(f"[MediaCrawler] 数据目录不存在: {data_dir}")
            return []

        results = []

        # 读取 jsonl 文件
        for jsonl_file in data_dir.glob("*contents*.jsonl"):
            with open(jsonl_file, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        item = json.loads(line.strip())
                        results.append(self._parse_item(item, platform))
                    except:
                        pass

        # 也尝试读取 json 文件
        for json_file in data_dir.glob("*contents*.json"):
            try:
                with open(json_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        for item in data:
                            results.append(self._parse_item(item, platform))
            except:
                pass

        return results

    def _parse_item(self, item: Dict, platform: str) -> Dict[str, Any]:
        """解析爬虫输出"""
        return {
            "id": f"media:{platform}:{item.get('note_id') or item.get('aweme_id') or item.get('id', '')}",
            "platform": platform,
            "title": item.get("title", ""),
            "content": item.get("desc") or item.get("content", ""),
            "author": item.get("nickname") or item.get("user_name", ""),
            "like_count": item.get("liked_count") or item.get("like_count", 0),
            "comment_count": item.get("comment_count", 0),
            "url": item.get("url", ""),
            "created_at": datetime.now().isoformat(),
        }

    def check_browser_ready(self) -> bool:
        """
        检查浏览器是否就绪（CDP 模式需要 Chrome 远程调试端口）

        Returns:
            bool: 浏览器是否已启动并监听 9222 端口
        """
        import socket
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            result = sock.connect_ex(('localhost', 9222))
            sock.close()
            return result == 0
        except:
            return False

    def get_browser_start_command(self) -> str:
        """获取启动浏览器的命令"""
        import platform
        system = platform.system()

        if system == "Darwin":  # macOS
            return (
                'open -a "Google Chrome" --args --remote-debugging-port=9222'
            )
        elif system == "Windows":
            return (
                '"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" --remote-debugging-port=9222'
            )
        else:  # Linux
            return 'google-chrome --remote-debugging-port=9222'


# 便捷函数
def search_weibo(keywords: List[str], limit: int = 20) -> List[Dict]:
    """搜索微博"""
    integration = MediaCrawlerIntegration()

    # 检查浏览器状态
    if not integration.check_browser_ready():
        print(f"[MediaCrawler] 浏览器未就绪，请先启动 Chrome 远程调试:")
        print(f"  {integration.get_browser_start_command()}")
        return []

    return integration.search("weibo", keywords, limit)


def search_zhihu(keywords: List[str], limit: int = 20) -> List[Dict]:
    """搜索知乎"""
    integration = MediaCrawlerIntegration()

    if not integration.check_browser_ready():
        print(f"[MediaCrawler] 浏览器未就绪，请先启动 Chrome 远程调试:")
        print(f"  {integration.get_browser_start_command()}")
        return []

    return integration.search("zhihu", keywords, limit)


def search_xiaohongshu(keywords: List[str], limit: int = 20) -> List[Dict]:
    """搜索小红书"""
    integration = MediaCrawlerIntegration()

    if not integration.check_browser_ready():
        print(f"[MediaCrawler] 浏览器未就绪，请先启动 Chrome 远程调试:")
        print(f"  {integration.get_browser_start_command()}")
        return []

    return integration.search("xiaohongshu", keywords, limit)


def check_browser_status() -> Dict[str, Any]:
    """检查浏览器状态"""
    integration = MediaCrawlerIntegration()
    ready = integration.check_browser_ready()

    return {
        "browser_ready": ready,
        "start_command": integration.get_browser_start_command() if not ready else None,
    }
