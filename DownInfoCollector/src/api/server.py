"""
FastAPI REST API 服务

提供 HTTP API 接口供外部调用。
"""

from datetime import datetime
from typing import Optional, List

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from ..storage.models import Article, Platform
from ..storage.repository import SQLiteStorage
from ..collector.deduplicator import Deduplicator
from ..collector.relevance_filter import RelevanceFilter
from ..adapters.industry_adapter import IndustryAdapter

app = FastAPI(
    title="DownInfoCollector API",
    description="羽绒行业信息采集器 API",
    version="0.1.0",
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 全局实例
storage = SQLiteStorage()
relevance_filter = RelevanceFilter()


# ========== 文章接口 ==========

@app.get("/articles", response_model=List[dict])
async def list_articles(
    platform: Optional[str] = None,
    min_relevance: float = Query(0.0, ge=0, le=1),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    keyword: Optional[str] = None,
    limit: int = Query(20, le=100),
    offset: int = 0,
):
    """
    查询文章列表

    - **platform**: 平台过滤 (weibo, wechat, industry_site, etc.)
    - **min_relevance**: 最低相关性分数 (0-1)
    - **start_date**: 开始日期 (ISO格式)
    - **end_date**: 结束日期 (ISO格式)
    - **keyword**: 全文搜索关键词
    """
    platform_enum = Platform(platform) if platform else None

    start_dt = datetime.fromisoformat(start_date) if start_date else None
    end_dt = datetime.fromisoformat(end_date) if end_date else None

    if keyword:
        articles = storage.search_articles(keyword, limit)
    else:
        articles = storage.get_articles(
            platform=platform_enum,
            min_relevance=min_relevance,
            start_date=start_dt,
            end_date=end_dt,
            limit=limit,
            offset=offset,
        )

    return [a.to_dict() for a in articles]


@app.get("/articles/{article_id}")
async def get_article(article_id: str):
    """获取单篇文章详情"""
    article = storage.get_article(article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return article.to_dict()


@app.get("/search", response_model=List[dict])
async def search_articles(
    q: str = Query(..., min_length=2),
    limit: int = Query(20, le=100),
):
    """
    全文搜索

    - **q**: 搜索关键词
    - **limit**: 返回数量
    """
    articles = storage.search_articles(q, limit)
    return [a.to_dict() for a in articles]


# ========== 统计接口 ==========

@app.get("/stats/overview")
async def get_stats_overview():
    """获取统计概览"""
    return storage.get_stats()


@app.get("/stats/by-platform")
async def get_stats_by_platform():
    """按平台统计"""
    stats = storage.get_stats()
    return stats.get("by_platform", {})


# ========== 采集接口 ==========

@app.post("/crawl/industry")
async def trigger_industry_crawl():
    """手动触发行业网站爬取"""
    adapter = IndustryAdapter()

    try:
        task = type('Task', (), {
            'params': {'site': 'cn_down'},
        })()

        articles = []
        async for article in adapter.crawl(task):
            relevance_filter.process(article)
            articles.append(article)

        saved = storage.save_articles(articles)

        return {
            "status": "success",
            "found": len(articles),
            "saved": saved,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ========== 健康检查 ==========

@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "ok",
        "version": "0.1.0",
        "timestamp": datetime.now().isoformat(),
    }
