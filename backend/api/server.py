# Backend API for DownInfoAssistant
# FastAPI server to serve unified price data and news

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict
from datetime import datetime, timedelta
import json
import os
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

def load_unified_data(date_str: str) -> Optional[dict]:
    """加载指定日期的统一格式数据"""
    file_path = DATA_DIR / f"{date_str}.json"
    if not file_path.exists():
        return None
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_simple_data(date_str: str) -> Optional[dict]:
    """加载简化格式数据（前端友好）"""
    file_path = DATA_DIR / f"{date_str}_simple.json"
    if not file_path.exists():
        return None
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_latest_price_date() -> Optional[str]:
    """获取最新价格数据日期"""
    if not DATA_DIR.exists():
        return None
    json_files = sorted(
        [f for f in DATA_DIR.glob("*.json") if not f.stem.endswith("_simple")],
        reverse=True
    )
    if not json_files:
        return None
    return json_files[0].stem


def get_all_price_dates() -> List[str]:
    """获取所有价格数据日期"""
    if not DATA_DIR.exists():
        return []
    json_files = sorted(
        [f for f in DATA_DIR.glob("*.json") if not f.stem.endswith("_simple")],
        reverse=True
    )
    return [f.stem for f in json_files]


# ============== API 路由 ==============

@app.get("/")
async def root():
    """API 根路径"""
    return {
        "name": "羽绒行情 API",
        "version": "2.0.0",
        "endpoints": [
            "/api/prices/latest",
            "/api/prices/{date}",
            "/api/prices/snapshot",
            "/api/prices/trend",
            "/api/prices/compare",
            "/api/news",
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
    """获取价格趋势数据"""
    if not DATA_DIR.exists():
        return []

    json_files = sorted(
        [f for f in DATA_DIR.glob("*.json") if not f.stem.endswith("_simple")],
        reverse=True
    )[:days]

    sku = f"{standard}-{feather_type}-{specification}"
    trend_data = []

    for file_path in json_files:
        data = load_simple_data(file_path.stem) or load_unified_data(file_path.stem)
        if not data:
            continue

        entries = data.get("entries", {})
        if sku in entries:
            entry = entries[sku]
            trend_data.append({
                "date": file_path.stem,
                "price": entry.get("price", 0),
                "unitPrice": entry.get("unitPrice", 0),
                "change": entry.get("sevenDayFluctuation", 0)
            })

    return list(reversed(trend_data))


@app.get("/api/prices/compare")
async def get_price_compare(
    skus: str = Query(default="FB-WD-90,FB-WG-90", description="SKU列表，逗号分隔"),
    days: int = Query(default=30, description="天数", ge=7, le=365)
):
    """获取多个 SKU 的对比数据"""
    if not DATA_DIR.exists():
        return {}

    json_files = sorted(
        [f for f in DATA_DIR.glob("*.json") if not f.stem.endswith("_simple")],
        reverse=True
    )[:days]

    sku_list = [s.strip() for s in skus.split(",")]
    compare_data = {sku: [] for sku in sku_list}

    for file_path in json_files:
        data = load_simple_data(file_path.stem) or load_unified_data(file_path.stem)
        if not data:
            continue

        entries = data.get("entries", {})
        for sku in sku_list:
            if sku in entries:
                entry = entries[sku]
                compare_data[sku].append({
                    "date": file_path.stem,
                    "price": entry.get("price", 0),
                    "unitPrice": entry.get("unitPrice", 0)
                })

    # 反转每个 SKU 的数据
    for sku in sku_list:
        compare_data[sku] = list(reversed(compare_data[sku]))

    return compare_data


@app.get("/api/prices/dates")
async def get_available_dates():
    """获取所有可用日期"""
    return {
        "dates": get_all_price_dates(),
        "latest": get_latest_price_date()
    }


@app.get("/api/news")
async def get_news(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    category: Optional[str] = Query(default=None, description="新闻分类"),
    source: Optional[str] = Query(default=None, description="新闻来源")
):
    """获取新闻列表（从 SQLite 数据库）"""
    # 从数据库获取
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
        "items": items
    }


@app.get("/api/advice")
async def get_advice():
    """获取采购建议（基于价格数据 + AI 分析）"""
    latest_date = get_latest_price_date()
    if not latest_date:
        return []

    data = load_simple_data(latest_date) or load_unified_data(latest_date)
    if not data:
        return []

    entries = data.get("entries", {})

    # 主要品种的价格摘要
    key_skus = ['FB-WG-95', 'FB-WG-90', 'FB-WD-95', 'FB-WD-90', 'FB-GD-90', 'FB-GG-90']
    price_summary = []
    for sku in key_skus:
        if sku in entries:
            e = entries[sku]
            ft_name = FEATHER_TYPE_NAMES.get(e.get("featherType", ""), "")
            change = e.get("sevenDayFluctuation", 0)
            direction = "上涨" if change > 0 else "下跌" if change < 0 else "持平"
            price_summary.append(
                f"{ft_name}{e.get('specification', 0)}%: "
                f"{e.get('unitPrice', 0):.0f}元/kg({direction}{abs(change):.1f}%)"
            )

    # 尝试 AI 分析
    ai_advice = None
    try:
        ai_advice = await _call_ai_for_advice(latest_date, price_summary)
    except Exception:
        pass

    # 构建建议列表
    advices = []

    # 基于 AI 分析的建议
    if ai_advice:
        advices.append({
            "id": "ai-1",
            "type": "insight",
            "title": "AI 市场分析",
            "content": ai_advice,
            "category": "综合",
            "priority": "high",
            "createdAt": latest_date,
            "source": "AI"
        })

    # 基于数据规则的建议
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
                    "source": "规则"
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
                    "source": "规则"
                })

    # 如果没有 AI 建议，提供默认建议
    if not ai_advice:
        advices.insert(0, {
            "id": "default-1",
            "type": "recommend",
            "title": "多源数据综合分析",
            "content": f"当前数据来自{len(data.get('sources', []))}个来源，质量评分{data.get('quality', {}).get('overall_score', 0)}%。白鸭绒90%价格{entries.get('FB-WD-90', {}).get('unitPrice', 0):.0f}元/kg，白鹅绒95%价格{entries.get('FB-WG-95', {}).get('unitPrice', 0):.0f}元/kg。AI 深度分析需要 LLM 服务支持。",
            "category": "综合",
            "priority": "medium",
            "createdAt": latest_date,
            "source": "系统"
        })

    return advices


async def _call_ai_for_advice(date: str, price_summary: list) -> Optional[str]:
    """调用 AI 生成采购建议"""
    import urllib.request

    prompt = f"""你是羽绒行业资深分析师。基于以下{date}日的价格数据，给出3条简短采购建议（共100字以内）：
{chr(10).join(price_summary)}
请从供需、季节性、风险三个角度分别给出建议。"""

    req_data = json.dumps({
        "model": "step-3.5-flash",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 200
    }).encode('utf-8')

    req = urllib.request.Request(
        'https://chatapi.stepfun.com/chatapi/v1/chat/completions',
        data=req_data,
        headers={
            'Content-Type': 'application/json',
            'Authorization': 'Bearer REVOKED_AI_API_KEY'
        }
    )

    import asyncio
    loop = asyncio.get_event_loop()

    def _fetch():
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode('utf-8'))
            return result['choices'][0]['message']['content']

    return await loop.run_in_executor(None, _fetch)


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
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "data_dir": str(DATA_DIR),
        "latest_price_date": get_latest_price_date(),
        "total_dates": len(get_all_price_dates())
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
