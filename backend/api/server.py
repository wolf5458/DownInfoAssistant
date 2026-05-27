# Backend API for DownInfoAssistant
# FastAPI server to serve unified price data and news

from fastapi import FastAPI, HTTPException, Query, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict
from datetime import datetime, timedelta
import json
import os
import hashlib
import secrets
from pathlib import Path
import sys

# Add paths for imports
_BACKEND_DIR = Path(__file__).parent
_PROJECT_ROOT = _BACKEND_DIR.parent
sys.path.insert(0, str(_BACKEND_DIR))
sys.path.insert(0, str(_PROJECT_ROOT))

# 导入数据库模块
from database import (
    get_prices_by_date as db_get_prices,
    get_prices_by_sku as db_get_trend,
    get_latest_date as db_get_latest_date,
    get_available_dates as db_get_dates,
    get_news as db_get_news,
    get_knowledge as db_get_knowledge,
)

# 导入 DownInfoCollector 数据库模块
try:
    from collector_db import (
        get_articles as get_collector_articles,
        get_article_by_id,
        search_articles as search_collector_articles,
        get_collector_stats,
        count_articles,
        is_collector_db_available,
        DEFAULT_MIN_RELEVANCE,
    )
    COLLECTOR_DB_AVAILABLE = True
except ImportError:
    COLLECTOR_DB_AVAILABLE = False
    print("[警告] collector_db 模块未找到，将使用本地数据库")

app = FastAPI(
    title="羽绒行情 API",
    description="羽绒行业全能信息助手 API - 价格行情、行业新闻、采购建议",
    version="2.1.0"
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应限制为具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 数据目录配置（JSON 备份）
DATA_DIR = _BACKEND_DIR / "data"

# ============== 管理员认证 ==============

# 管理员密码（从环境变量读取，默认为 admin123）
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

# 简单的 token 存储（生产环境应使用 Redis 等）
_admin_tokens: Dict[str, datetime] = {}


def verify_admin_token(authorization: Optional[str] = Header(None)) -> bool:
    """验证管理员 token"""
    if not authorization:
        raise HTTPException(status_code=401, detail="未提供认证信息")

    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="无效的认证格式")

    token = authorization[7:]  # 去掉 "Bearer " 前缀

    if token not in _admin_tokens:
        raise HTTPException(status_code=401, detail="无效的 token")

    # 检查是否过期（24小时）
    if datetime.now() - _admin_tokens[token] > timedelta(hours=24):
        del _admin_tokens[token]
        raise HTTPException(status_code=401, detail="token 已过期")

    return True


class LoginRequest(BaseModel):
    password: str


# ============== 数据模型 (统一格式) ==============

class UnifiedPriceEntry(BaseModel):
    """统一价格条目"""
    sku: str
    standard: str
    featherType: str
    specification: int
    price: float
    unitPrice: float
    sevenDayFluctuation: float = 0.0
    comparedLastYear: float = 0.0
    date: str = ""
    source: str = ""


class PriceSnapshot(BaseModel):
    """价格快照（用于首页展示）"""
    sku: str
    standard: str
    featherType: str
    specification: int
    price: float
    unitPrice: float
    change: float
    trend: str  # up, down, stable
    source: str
    date: str


class NewsItem(BaseModel):
    """新闻条目"""
    id: str
    title: str
    summary: Optional[str] = None
    source: str
    url: Optional[str] = None
    publishedAt: str
    category: Optional[str] = None
    tags: List[str] = []


class PurchaseAdvice(BaseModel):
    """采购建议"""
    id: str
    title: str
    content: str
    category: str  # 建议, 预测, 风险
    priority: str  # high, medium, low
    createdAt: str


class KnowledgeItem(BaseModel):
    """知识条目"""
    id: str
    title: str
    content: str
    category: str  # 标准, 技术, 政策, 科普
    tags: List[str] = []


# ============== 常量映射 ==============

FEATHER_TYPE_NAMES = {
    "WD": "白鸭绒",
    "GD": "灰鸭绒",
    "WG": "白鹅绒",
    "GG": "灰鹅绒",
}

STANDARD_NAMES = {
    "GB": "国标",
    "FB": "服装标",
    "QB": "寝具标",
    "EN": "欧标",
    "US": "美标",
    "JP": "日标",
}


# ============== 辅助函数 ==============

def load_price_data_from_db(date_str: str) -> Optional[dict]:
    """从 SQLite 数据库加载价格数据（替代 JSON 文件）"""
    try:
        from database import get_prices_by_date
        prices = get_prices_by_date(date_str)
        if not prices:
            return None

        # 转换为前端期望的格式
        entries = {}
        for p in prices:
            sku = p['sku']
            entries[sku] = {
                "standard": p['standard'],
                "featherType": p['feather_type'],
                "specification": p['specification'],
                "unitPrice": p['unit_price'],
                "ourPrice": p.get('our_price'),
                "algorithm": p.get('algorithm', 'single_source'),
                "sourceCount": p.get('source_count', 1),
                "sevenDayFluctuation": p.get('fluctuation', 0),
                "comparedLastYear": p.get('year_change', 0),
                "source": p.get('source', 'unknown')
            }

        return {
            "sources": ["sqlite"],
            "quality": {},
            "entries": entries
        }
    except Exception as e:
        print(f"加载价格数据失败: {e}")
        return None


def load_unified_data(date_str: str) -> Optional[dict]:
    """加载指定日期的统一格式数据（从 SQLite）"""
    return load_price_data_from_db(date_str)


def load_simple_data(date_str: str) -> Optional[dict]:
    """加载简化格式数据（从 SQLite）"""
    return load_price_data_from_db(date_str)


def get_latest_price_date() -> Optional[str]:
    """获取最新价格数据日期（从 SQLite 数据库）"""
    try:
        from database import get_latest_date
        return get_latest_date()
    except Exception:
        return None


def get_all_price_dates() -> List[str]:
    """获取所有价格数据日期（从 SQLite 数据库）"""
    try:
        from database import get_available_dates
        return get_available_dates()
    except Exception:
        return []


# ============== API 路由 ==============

@app.get("/")
async def root():
    """API 根路径"""
    return {
        "name": "羽绒行情 API",
        "version": "2.1.0",
        "endpoints": [
            "/api/prices/latest",
            "/api/prices/{date}",
            "/api/prices/snapshot",
            "/api/prices/trend",
            "/api/prices/compare",
            "/api/news",
            "/api/news/{news_id}",
            "/api/collector/stats",
            "/api/collector/platforms",
            "/api/advice",
            "/api/knowledge"
        ]
    }


@app.get("/api/prices/latest")
async def get_latest_prices():
    """获取最新价格数据（统一格式）"""
    latest_date = get_latest_price_date()
    if not latest_date:
        raise HTTPException(status_code=404, detail="暂无价格数据")

    data = load_simple_data(latest_date) or load_unified_data(latest_date)
    if not data:
        raise HTTPException(status_code=404, detail="价格数据加载失败")

    return {
        "date": latest_date,
        "sources": data.get("sources", []),
        "quality": data.get("quality", {}),
        "entries": data.get("entries", {})
    }


@app.get("/api/prices/snapshot")
async def get_price_snapshot():
    """获取价格快照（首页卡片展示）"""
    latest_date = get_latest_price_date()
    if not latest_date:
        return []

    data = load_simple_data(latest_date) or load_unified_data(latest_date)
    if not data:
        return []

    entries = data.get("entries", {})
    snapshots = []

    # 主要 SKU 列表（首页展示）
    display_skus = [
        "FB-WG-95", "FB-WG-90", "FB-WG-80",
        "FB-WD-95", "FB-WD-90", "FB-WD-80", "FB-WD-70",
        "FB-GD-90", "FB-GD-80",
        "FB-GG-90", "FB-GG-80",
    ]

    for sku in display_skus:
        if sku in entries:
            entry = entries[sku]
            change = entry.get("sevenDayFluctuation", 0)
            trend = "up" if change > 0 else "down" if change < 0 else "stable"

            snapshots.append({
                "sku": sku,
                "standard": entry.get("standard", ""),
                "standardName": STANDARD_NAMES.get(entry.get("standard", ""), ""),
                "featherType": entry.get("featherType", ""),
                "featherTypeName": FEATHER_TYPE_NAMES.get(entry.get("featherType", ""), ""),
                "specification": entry.get("specification", 0),
                "price": entry.get("price", 0),
                "unitPrice": entry.get("unitPrice", 0),
                "change": change,
                "trend": trend,
                "source": entry.get("source", ""),
                "date": latest_date
            })

    return snapshots


@app.get("/api/prices/trend")
async def get_price_trend(
    standard: str = Query(default="FB", description="标准: GB, FB, QB, EN, US, JP"),
    feather_type: str = Query(default="WD", description="品类: WD, GD, WG, GG"),
    specification: int = Query(default=90, description="含绒量: 95, 90, 85, 80, 70, 60, 50"),
    days: int = Query(default=30, description="天数", ge=7, le=365)
):
    """获取价格趋势数据（从 SQLite）"""
    try:
        from database import get_available_dates, get_prices_by_date

        dates = get_available_dates(limit=days)
        sku = f"{standard}-{feather_type}-{specification}"
        trend_data = []

        for date_str in dates:
            prices = get_prices_by_date(date_str)
            for p in prices:
                if p['sku'] == sku:
                    trend_data.append({
                        "date": date_str,
                        "price": p.get('unit_price', 0) * 10,  # 万元/吨
                        "unitPrice": p.get('unit_price', 0),
                        "change": p.get('fluctuation', 0)
                    })
                    break

        return list(reversed(trend_data))
    except Exception as e:
        print(f"获取趋势数据失败: {e}")
        return []


@app.get("/api/prices/compare")
async def get_price_compare(
    skus: str = Query(default="FB-WD-90,FB-WG-90", description="SKU列表，逗号分隔"),
    days: int = Query(default=30, description="天数", ge=7, le=365)
):
    """获取多个 SKU 的对比数据（从 SQLite）"""
    try:
        from database import get_available_dates, get_prices_by_date

        dates = get_available_dates(limit=days)
        sku_list = [s.strip() for s in skus.split(",")]
        compare_data = {sku: [] for sku in sku_list}

        for date_str in dates:
            prices = get_prices_by_date(date_str)
            prices_by_sku = {p['sku']: p for p in prices}

            for sku in sku_list:
                if sku in prices_by_sku:
                    p = prices_by_sku[sku]
                    compare_data[sku].append({
                        "date": date_str,
                        "price": p.get('unit_price', 0) * 10,
                        "unitPrice": p.get('unit_price', 0)
                    })

        # 反转每个 SKU 的数据（按时间正序）
        for sku in sku_list:
            compare_data[sku] = list(reversed(compare_data[sku]))

        return compare_data
    except Exception as e:
        print(f"获取对比数据失败: {e}")
        return {}


@app.get("/api/prices/dates")
async def get_available_dates():
    """获取所有可用日期"""
    return {
        "dates": get_all_price_dates(),
        "latest": get_latest_price_date()
    }


@app.get("/api/prices/{date}")
async def get_prices_by_date(date: str):
    """获取指定日期的价格数据"""
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="日期格式错误，应为 YYYY-MM-DD")

    data = load_simple_data(date) or load_unified_data(date)
    if not data:
        raise HTTPException(status_code=404, detail=f"未找到 {date} 的价格数据")

    return {
        "date": date,
        "sources": data.get("sources", []),
        "quality": data.get("quality", {}),
        "entries": data.get("entries", {})
    }


@app.get("/api/news")
async def get_news(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    category: Optional[str] = Query(default=None, description="新闻分类"),
    source: Optional[str] = Query(default=None, description="新闻来源/平台"),
    min_relevance: float = Query(default=0.3, ge=0, le=1, description="最低相关性分数"),
    search: Optional[str] = Query(default=None, description="搜索关键词"),
    days: int = Query(default=7, ge=1, le=30, description="时效性：最近N天"),
):
    """获取新闻列表（优先从 DownInfoCollector 数据库读取）

    当 DownInfoCollector 数据库可用时，直接从中读取并按相关性筛选；
    否则回退到本地数据库。

    默认过滤规则：
    1. 排除价格/行情内容（在数据板块展示）
    2. 只返回最近N天的新闻（默认3天）
    """
    # 优先使用 DownInfoCollector
    if COLLECTOR_DB_AVAILABLE and is_collector_db_available():
        # 搜索模式
        if search:
            items = search_collector_articles(
                query=search,
                limit=limit,
                min_relevance=min_relevance,
            )
            total = len(items)
        else:
            # 获取文章（排除价格，限制时效）
            items = get_collector_articles(
                limit=limit,
                offset=offset,
                platform=source,
                min_relevance=min_relevance,
                category=category,
                exclude_price=True,  # 排除价格内容
                recency_days=days,   # 时效性限制
            )
            total = len(items)  # 简化计数

        # 转换为前端 API 格式（含去重）
        result_items = []
        seen_titles = set()
        for item in items:
            title = item.get("title", "")
            if title in seen_titles:
                continue
            seen_titles.add(title)

            tags = item.get("tags", [])
            if isinstance(tags, str):
                try:
                    tags = json.loads(tags)
                except:
                    tags = []

            result_items.append({
                "id": str(item.get("id", "")),
                "title": item.get("title", ""),
                "summary": item.get("summary", ""),
                "source": item.get("source", ""),
                "url": item.get("url", ""),
                "publishedAt": item.get("publishedAt", ""),
                "category": item.get("category", ""),
                "tags": tags,
                "relevanceScore": item.get("relevanceScore", 0.0),
                "platform": item.get("platform", ""),
                "authorName": item.get("authorName", ""),
                "contentType": item.get("contentType", ""),
                "images": item.get("images", []),
                "videos": item.get("videos", []),
            })

        return {
            "total": len(result_items),
            "items": result_items,
            "source": "downinfo_collector",
        }

    # 回退到本地数据库
    news_items = db_get_news(limit=limit + offset, category=category)

    # 转换格式
    items = []
    for i, item in enumerate(news_items[offset:offset + limit]):
        tags = item.get("tags", "[]")
        if isinstance(tags, str):
            try:
                tags = json.loads(tags)
            except:
                tags = []

        items.append({
            "id": str(item.get("id", i)),
            "title": item.get("title", ""),
            "summary": item.get("excerpt", ""),
            "source": item.get("source", ""),
            "url": item.get("source_url", ""),
            "publishedAt": item.get("published_at", ""),
            "category": item.get("category", ""),
            "tags": tags
        })

    return {
        "total": len(items),
        "items": items,
        "source": "local_db",
    }


@app.get("/api/news/{news_id}")
async def get_news_detail(news_id: str):
    """获取单条新闻详情（优先从 DownInfoCollector 数据库读取）"""
    # 优先从 DownInfoCollector 获取
    if COLLECTOR_DB_AVAILABLE and is_collector_db_available():
        article = get_article_by_id(news_id)
        if article:
            tags = article.get("tags", [])
            if isinstance(tags, str):
                try:
                    tags = json.loads(tags)
                except:
                    tags = []

            return {
                "id": str(article.get("id", "")),
                "title": article.get("title", ""),
                "content": article.get("content", ""),
                "summary": article.get("summary", ""),
                "category": article.get("category", ""),
                "source": article.get("source", ""),
                "sourceUrl": article.get("url", ""),
                "publishedAt": article.get("publishedAt", ""),
                "tags": tags,
                "relevanceScore": article.get("relevanceScore", 0.0),
                "platform": article.get("platform", ""),
                "authorName": article.get("authorName", ""),
                "images": article.get("images", []),
                "videos": article.get("videos", []),
            }

    # 回退到本地数据库
    try:
        news_id_int = int(news_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="新闻不存在")

    from database import get_connection as db_get_conn

    with db_get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM news WHERE id = ?", (news_id_int,))
        row = cursor.fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="新闻不存在")

    item = dict(row)
    tags = item.get("tags", "[]")
    if isinstance(tags, str):
        try:
            tags = json.loads(tags)
        except:
            tags = []

    return {
        "id": str(item.get("id", "")),
        "title": item.get("title", ""),
        "content": item.get("content") or "",
        "excerpt": item.get("excerpt", ""),
        "category": item.get("category", ""),
        "source": item.get("source", ""),
        "sourceUrl": item.get("source_url", ""),
        "publishedAt": item.get("published_at", ""),
        "tags": tags,
    }


@app.get("/api/collector/stats")
async def get_collector_stats_endpoint():
    """获取 DownInfoCollector 数据库统计信息"""
    if not COLLECTOR_DB_AVAILABLE:
        return {
            "available": False,
            "error": "collector_db 模块未安装"
        }

    stats = get_collector_stats()
    return stats


@app.get("/api/collector/platforms")
async def get_collector_platforms():
    """获取 DownInfoCollector 平台列表"""
    if not COLLECTOR_DB_AVAILABLE or not is_collector_db_available():
        return {"platforms": []}

    stats = get_collector_stats()
    by_platform = stats.get("by_platform", {})

    platforms = []
    platform_names = {
        "weibo": "微博",
        "zhihu": "知乎",
        "toutiao": "今日头条",
        "bilibili": "B站",
        "douyin": "抖音",
        "industry_site": "行业网站",
        "rss": "RSS订阅",
        "hotlist": "热榜",
    }

    for platform_id, count in by_platform.items():
        platforms.append({
            "id": platform_id,
            "name": platform_names.get(platform_id, platform_id),
            "count": count,
        })

    # 按数量排序
    platforms.sort(key=lambda x: x["count"], reverse=True)

    return {"platforms": platforms}


@app.get("/api/advice")
async def get_advice():
    """获取采购建议（基于价格数据 + AI 分析）"""
    # 使用新的 AI 采购建议服务
    try:
        sys.path.insert(0, str(_BACKEND_DIR))
        from advice_service import generate_ai_purchase_advices

        advices = generate_ai_purchase_advices()

        # 转换格式以匹配前端
        return advices

    except Exception as e:
        print(f"AI 建议生成失败: {e}")
        # 回退到规则建议
        return _get_rule_based_advices()


def _get_rule_based_advices():
    """规则建议（AI 失败时的回退）"""
    latest_date = get_latest_price_date()
    if not latest_date:
        return []

    data = load_simple_data(latest_date) or load_unified_data(latest_date)
    if not data:
        return []

    entries = data.get("entries", {})
    advices = []

    key_skus = ['FB-WG-90', 'FB-WD-90', 'FB-GD-90', 'FB-GG-90']
    for sku in key_skus:
        if sku in entries:
            e = entries[sku]
            ft_name = FEATHER_TYPE_NAMES.get(e.get("featherType", ""), "")
            spec = e.get("specification", 0)
            change = e.get("sevenDayFluctuation", 0)
            price = e.get("unitPrice", 0)

            if change < -1.5:
                advices.append({
                    "id": f"rule-{sku}",
                    "type": "recommend",
                    "title": f"{ft_name}{spec}%：价格回调，可考虑适量采购",
                    "content": f"{ft_name}{spec}%当前价格{price:.0f}元/kg，7日跌幅{change:.2f}%，处于回调区间。若需求稳定，可逢低适量采购。",
                    "category": ft_name,
                    "priority": "high" if change < -3 else "medium",
                    "createdAt": latest_date,
                    "actionable": True
                })
            elif change > 3:
                advices.append({
                    "id": f"rule-{sku}",
                    "type": "warning",
                    "title": f"{ft_name}{spec}%：价格快速上涨，建议观望",
                    "content": f"{ft_name}{spec}%当前价格{price:.0f}元/kg，7日涨幅{change:.2f}%，上涨过快。建议暂缓采购，待价格回调后再行决策。",
                    "category": ft_name,
                    "priority": "high",
                    "createdAt": latest_date,
                    "actionable": True
                })

    return advices


@app.get("/api/knowledge")
async def get_knowledge(
    category: Optional[str] = Query(default=None, description="知识分类"),
    limit: int = Query(default=20, ge=1, le=100)
):
    """获取专业知识（从 SQLite 数据库）"""
    # 从数据库获取
    knowledge_items = db_get_knowledge(category=category, limit=limit)

    # 转换格式
    items = []
    for i, item in enumerate(knowledge_items):
        tags = item.get("tags", "[]")
        if isinstance(tags, str):
            try:
                tags = json.loads(tags)
            except:
                tags = []

        items.append({
            "id": str(item.get("id", i)),
            "title": item.get("title", ""),
            "content": item.get("content", ""),
            "category": item.get("category", ""),
            "tags": tags,
            "source": item.get("source", ""),
            "updatedAt": item.get("updated_at", "")
        })

    return items


@app.get("/api/health")
async def health_check():
    """健康检查"""
    result = {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "data_dir": str(DATA_DIR),
        "latest_price_date": get_latest_price_date(),
        "total_dates": len(get_all_price_dates()),
        "collector_db": {
            "available": False,
            "total_articles": 0,
        }
    }

    # 添加 collector DB 状态
    if COLLECTOR_DB_AVAILABLE:
        try:
            stats = get_collector_stats()
            result["collector_db"] = {
                "available": stats.get("available", False),
                "total_articles": stats.get("total_articles", 0),
                "high_relevance_count": stats.get("high_relevance_count", 0),
                "avg_relevance": stats.get("avg_relevance", 0),
            }
        except Exception as e:
            result["collector_db"]["error"] = str(e)

    return result


# ============== 信息源管理 API ==============

@app.get("/api/sources")
async def list_sources(
    status: Optional[str] = Query(default=None, description="状态: active, pending, all")
):
    """获取信息源列表"""
    try:
        from source_discovery import get_active_sources, get_pending_sources, init_source_table

        init_source_table()

        if status == "pending":
            sources = get_pending_sources()
        elif status == "active":
            sources = get_active_sources()
        else:
            # 返回所有
            active = get_active_sources()
            pending = get_pending_sources()
            sources = active + pending

        return {
            "total": len(sources),
            "sources": sources
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取信息源失败: {e}")


@app.post("/api/sources/discover")
async def discover_sources(max_per_seed: int = Query(default=5, ge=1, le=20)):
    """运行信息源发现"""
    try:
        from source_discovery import run_discovery, init_source_table

        init_source_table()

        # 在后台运行发现
        import threading
        thread = threading.Thread(target=run_discovery, args=(max_per_seed,))
        thread.start()

        return {
            "status": "started",
            "message": f"信息源发现已启动，每个种子源最多发现 {max_per_seed} 个新源"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"启动发现失败: {e}")


@app.post("/api/sources/{source_id}/approve")
async def approve_source(source_id: int):
    """批准信息源（启用）"""
    try:
        from database import get_connection

        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE news_sources
                SET status = 'active'
                WHERE id = ?
            """, (source_id,))
            conn.commit()

            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="信息源不存在")

            return {"status": "approved", "source_id": source_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"批准失败: {e}")


@app.post("/api/sources/{source_id}/reject")
async def reject_source(source_id: int):
    """拒绝信息源（禁用）"""
    try:
        from database import get_connection

        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE news_sources
                SET status = 'rejected'
                WHERE id = ?
            """, (source_id,))
            conn.commit()

            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="信息源不存在")

            return {"status": "rejected", "source_id": source_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"拒绝失败: {e}")


@app.delete("/api/sources/{source_id}")
async def delete_source(source_id: int):
    """删除信息源"""
    try:
        from database import get_connection

        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM news_sources WHERE id = ?", (source_id,))
            conn.commit()

            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="信息源不存在")

            return {"status": "deleted", "source_id": source_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除失败: {e}")


# ============== 管理员 API ==============

@app.post("/api/admin/login")
async def admin_login(request: LoginRequest):
    """管理员登录"""
    if request.password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="密码错误")

    # 生成 token
    token = secrets.token_urlsafe(32)
    _admin_tokens[token] = datetime.now()

    return {"token": token, "message": "登录成功"}


@app.get("/api/admin/status")
async def get_admin_status(authorization: Optional[str] = Header(None)):
    """获取系统状态（需要认证）"""
    verify_admin_token(authorization)

    with get_connection() as conn:
        cursor = conn.cursor()

        # 价格数据条数
        cursor.execute("SELECT COUNT(*) as count FROM prices")
        price_count = cursor.fetchone()['count']

        # 新闻数量
        cursor.execute("SELECT COUNT(*) as count FROM news")
        news_count = cursor.fetchone()['count']

        # 信息源统计
        cursor.execute("SELECT COUNT(*) as count FROM news_sources WHERE status = 'active'")
        active_sources = cursor.fetchone()['count']

        cursor.execute("SELECT COUNT(*) as count FROM news_sources WHERE status = 'pending'")
        pending_sources = cursor.fetchone()['count']

    return {
        "priceDataCount": price_count,
        "newsCount": news_count,
        "activeSources": active_sources,
        "pendingSources": pending_sources,
        "latestPriceDate": get_latest_price_date(),
    }


@app.get("/api/admin/sources")
async def admin_list_sources(
    status: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(None)
):
    """管理员获取信息源列表"""
    verify_admin_token(authorization)
    return await list_sources(status)


@app.post("/api/admin/sources/discover")
async def admin_discover_sources(
    max_per_seed: int = Query(default=5),
    authorization: Optional[str] = Header(None)
):
    """管理员运行信息源发现"""
    verify_admin_token(authorization)
    return await discover_sources(max_per_seed)


@app.post("/api/admin/sources/{source_id}/approve")
async def admin_approve_source(source_id: int, authorization: Optional[str] = Header(None)):
    """管理员批准信息源"""
    verify_admin_token(authorization)
    return await approve_source(source_id)


@app.post("/api/admin/sources/{source_id}/reject")
async def admin_reject_source(source_id: int, authorization: Optional[str] = Header(None)):
    """管理员拒绝信息源"""
    verify_admin_token(authorization)
    return await reject_source(source_id)


@app.delete("/api/admin/sources/{source_id}")
async def admin_delete_source(source_id: int, authorization: Optional[str] = Header(None)):
    """管理员删除信息源"""
    verify_admin_token(authorization)
    return await delete_source(source_id)


@app.post("/api/admin/collect")
async def admin_collect_data(
    sources: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(None)
):
    """管理员手动触发数据采集

    sources 参数：
    - prices 或留空：采集价格数据
    - news：采集新闻数据
    - all：采集全部
    """
    verify_admin_token(authorization)

    results = []

    try:
        import subprocess

        # 1. 价格数据采集
        if not sources or sources in ["prices", "all"]:
            cmd = ["python3", str(_PROJECT_ROOT / "unified_fetcher.py"), "fetch"]
            result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(_PROJECT_ROOT))
            if result.returncode == 0:
                results.append("价格数据采集成功")
            else:
                results.append(f"价格数据采集失败: {result.stderr[:100]}")

        # 2. 新闻数据采集（优先使用 DownInfoCollector）
        if sources in ["news", "all"] or not sources:
            from news_collector import collect_news, is_collector_available

            if is_collector_available():
                # 使用 DownInfoCollector 数据库
                news_count = len(collect_news(use_collector=True, use_ai_filter=False))
                results.append(f"新闻采集成功（DownInfoCollector），共 {news_count} 条")
            else:
                # 回退到 TrendRadar
                news_count = len(collect_news(use_collector=False, use_trendradar_db=True, use_ai_filter=True))
                results.append(f"新闻采集成功（TrendRadar），共 {news_count} 条")

        return {"status": "success", "message": " | ".join(results)}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"采集失败: {e}")


# ============== 行业报告 API ==============

@app.get("/api/reports")
async def list_reports(limit: int = Query(default=10, ge=1, le=50)):
    """获取历史报告列表"""
    try:
        from report_generator import list_reports
        reports = list_reports(limit)
        return {"total": len(reports), "reports": reports}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取报告列表失败: {e}")


@app.get("/api/reports/{date}")
async def get_report(date: str):
    """获取报告内容"""
    try:
        from report_generator import get_report_content
        content = get_report_content(date)
        if not content:
            raise HTTPException(status_code=404, detail="报告不存在")
        return {"date": date, "content": content}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取报告失败: {e}")


@app.post("/api/admin/reports/generate")
async def generate_report(authorization: Optional[str] = Header(None)):
    """管理员生成报告"""
    verify_admin_token(authorization)

    try:
        from report_generator import generate_daily_report
        file_path = generate_daily_report()
        return {"status": "success", "path": file_path}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成报告失败: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
