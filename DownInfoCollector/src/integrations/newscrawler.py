"""
NewsCrawler 集成模块

直接调用 NewsCrawler 项目的 ExtractorService 进行新闻内容提取。
支持：微信公众号、今日头条、网易新闻、搜狐、腾讯、BBC、CNN、Twitter等12个平台。
"""

import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List

# NewsCrawler 项目路径
NEWSCRAWLER_PATH = Path(__file__).parent.parent.parent.parent / "NewsCrawler"


class NewsCrawlerIntegration:
    """
    NewsCrawler 集成

    使用 ExtractorService 统一入口，自动检测平台并提取内容。
    """

    def __init__(self):
        if not NEWSCRAWLER_PATH.exists():
            raise FileNotFoundError(
                f"NewsCrawler 项目未找到: {NEWSCRAWLER_PATH}\n"
                "请确保 NewsCrawler 已克隆到 DownInfoAssistant 目录下"
            )

        # 添加项目根目录到 Python 路径（让 news_extractor_core 可导入）
        if str(NEWSCRAWLER_PATH) not in sys.path:
            sys.path.insert(0, str(NEWSCRAWLER_PATH))

        # 延迟导入，确保路径已设置
        self._initialized = False
        self._ExtractorService = None
        self._detect_platform = None

    def _ensure_initialized(self):
        """延迟初始化，避免导入错误"""
        if self._initialized:
            return

        try:
            from news_extractor_core.services import ExtractorService, detect_platform
            self._ExtractorService = ExtractorService
            self._detect_platform = detect_platform
            self._initialized = True
        except ImportError as e:
            raise ImportError(
                f"无法导入 NewsCrawler 核心模块: {e}\n"
                f"请确保已安装 NewsCrawler 的依赖: cd {NEWSCRAWLER_PATH} && uv sync"
            )

    def extract(self, url: str, cookie: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        提取文章内容

        Args:
            url: 文章 URL
            cookie: 可选的 Cookie（某些平台需要）

        Returns:
            提取的文章内容，失败返回 None
        """
        self._ensure_initialized()

        try:
            # 使用 ExtractorService 统一接口
            news_item, platform = self._ExtractorService.extract_news(url, cookie=cookie)

            print(f"[NewsCrawler] 成功提取 {platform} 文章: {news_item.title[:30] if news_item.title else url[:50]}...")

            return self._parse_result(news_item, platform, url)

        except ValueError as e:
            print(f"[NewsCrawler] 平台不支持或URL无效: {e}")
            return None
        except Exception as e:
            print(f"[NewsCrawler] 提取失败: {e}")
            return None

    def extract_batch(self, urls: List[str], cookie: Optional[str] = None) -> List[Dict[str, Any]]:
        """批量提取"""
        results = []
        for url in urls:
            result = self.extract(url, cookie=cookie)
            if result:
                results.append(result)
        return results

    def detect_platform(self, url: str) -> Optional[str]:
        """
        检测平台

        Args:
            url: 文章 URL

        Returns:
            平台名称，无法识别返回 None
        """
        self._ensure_initialized()
        return self._detect_platform(url)

    def get_supported_platforms(self) -> List[Dict[str, str]]:
        """获取支持的平台列表"""
        self._ensure_initialized()
        from news_extractor_core.services import get_supported_platforms
        return get_supported_platforms()

    def _parse_result(self, news_item, platform: str, url: str) -> Dict[str, Any]:
        """解析 NewsItem 为统一格式"""
        # NewsItem 已有 to_dict() 方法
        data = news_item.to_dict()

        # 提取正文（texts 是已经分离好的文本列表）
        texts = data.get("texts", [])
        content = "\n\n".join(texts) if texts else ""

        # 提取图片
        images = data.get("images", [])

        # 提取视频
        videos = data.get("videos", [])

        # 提取元信息
        meta_info = data.get("meta_info", {})

        return {
            "id": f"news:{platform}:{data.get('news_id', '')}",
            "platform": platform,
            "title": data.get("title", ""),
            "content": content,
            "summary": content[:200] if content else "",
            "images": images,
            "videos": videos,
            "url": url,
            "author": meta_info.get("author_name", ""),
            "published_at": meta_info.get("publish_time", ""),
            "created_at": datetime.now().isoformat(),
        }


# 便捷函数
def extract_wechat_article(url: str) -> Optional[Dict]:
    """提取微信公众号文章"""
    integration = NewsCrawlerIntegration()
    return integration.extract(url)


def extract_news(url: str, cookie: Optional[str] = None) -> Optional[Dict]:
    """提取新闻文章（自动识别平台）"""
    integration = NewsCrawlerIntegration()
    return integration.extract(url, cookie=cookie)


def get_supported_platforms() -> List[Dict[str, str]]:
    """获取支持的平台列表"""
    integration = NewsCrawlerIntegration()
    return integration.get_supported_platforms()
