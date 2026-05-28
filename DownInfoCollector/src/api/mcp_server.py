"""
MCP Server - 供 DownInfoAssistant 调用

提供以下工具：
- get_recent_news: 获取最近N小时的行业新闻
- search_industry_info: 搜索行业相关信息
- get_platform_hot_topics: 获取平台热门话题
"""

from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

from fastmcp import FastMCP

from ..storage.models import Platform
from ..storage.repository import SQLiteStorage
from ..collector.relevance_filter import RelevanceFilter


# 创建 MCP Server
mcp = FastMCP("down-info-collector")

# 全局实例
storage = SQLiteStorage()
relevance_filter = RelevanceFilter()


@mcp.tool()
async def get_recent_news(
    hours: int = 24,
    platforms: Optional[List[str]] = None,
    min_relevance: float = 0.5,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """
    获取最近N小时的行业新闻

    Args:
        hours: 时间范围（小时），默认24小时
        platforms: 指定平台列表，为空则全部
        min_relevance: 最低相关性分数，默认0.5
        limit: 返回数量限制，默认50

    Returns:
        文章列表，按发布时间倒序
    """
    start_date = datetime.now() - timedelta(hours=hours)

    platform_enums = None
    if platforms:
        platform_enums = [Platform(p) for p in platforms]

    articles = storage.get_articles(
        platform=platform_enums[0] if platform_enums else None,
        min_relevance=min_relevance,
        start_date=start_date,
        limit=limit,
    )

    return [a.to_dict() for a in articles]


@mcp.tool()
async def search_industry_info(
    query: str,
    top_k: int = 10,
) -> List[Dict[str, Any]]:
    """
    搜索行业相关信息

    Args:
        query: 搜索关键词或问题
        top_k: 返回数量，默认10

    Returns:
        相关文章列表
    """
    articles = storage.search_articles(query, top_k)
    return [a.to_dict() for a in articles]


@mcp.tool()
async def get_platform_hot_topics(
    platform: str = "weibo",
    limit: int = 20,
) -> List[Dict[str, Any]]:
    """
    获取平台热门话题

    Args:
        platform: 平台名称，默认weibo
        limit: 返回数量，默认20

    Returns:
        热门话题/文章列表
    """
    platform_enum = Platform(platform)

    articles = storage.get_articles(
        platform=platform_enum,
        limit=limit,
    )

    return [a.to_dict() for a in articles]


@mcp.tool()
async def get_stats() -> Dict[str, Any]:
    """
    获取采集统计信息

    Returns:
        统计信息字典
    """
    return storage.get_stats()


@mcp.tool()
async def get_article_by_id(article_id: str) -> Optional[Dict[str, Any]]:
    """
    根据ID获取文章详情

    Args:
        article_id: 文章ID

    Returns:
        文章详情，不存在则返回None
    """
    article = storage.get_article(article_id)
    return article.to_dict() if article else None


# 启动入口
def run_mcp_server():
    """启动 MCP Server"""
    mcp.run()


if __name__ == "__main__":
    run_mcp_server()
