"""
FastAPI 后端服务
API Server for DownInfoAssistant

提供：
- 价格数据 API
- 新闻数据 API
- 知识库数据 API
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import json
import os
from datetime import datetime
from typing import Optional

app = FastAPI(
    title="DownInfoAssistant API",
    description="羽绒行情全能信息助手 API",
    version="1.0.0",
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def load_json_file(filename: str) -> Optional[dict]:
    """加载 JSON 文件"""
    filepath = os.path.join(DATA_DIR, filename)
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


# ═══════════════════════════════════════════════════════════════
# 健康检查
# ═══════════════════════════════════════════════════════════════

@app.get("/api/health")
async def health_check():
    """健康检查"""
    # 查找最新价格日期
    latest_date = None
    if os.path.exists(DATA_DIR):
        files = [f for f in os.listdir(DATA_DIR) if f.endswith("_simple.json")]
        if files:
            dates = [f.replace("_simple.json", "") for f in files]
            dates.sort(reverse=True)
            latest_date = dates[0] if dates else None

    return {
        "status": "ok",
        "timestamp": datetime.now().isoformat(),
        "latest_price_date": latest_date,
    }


# ═══════════════════════════════════════════════════════════════
# 价格 API
# ═══════════════════════════════════════════════════════════════

@app.get("/api/prices/latest")
async def get_latest_prices():
    """获取最新价格数据"""
    # 查找最新日期
    if not os.path.exists(DATA_DIR):
        raise HTTPException(status_code=404, detail="数据目录不存在")

    files = [f for f in os.listdir(DATA_DIR) if f.endswith("_simple.json")]
    if not files:
        raise HTTPException(status_code=404, detail="无价格数据")

    dates = [f.replace("_simple.json", "") for f in files]
    dates.sort(reverse=True)
    latest_file = f"{dates[0]}_simple.json"

    data = load_json_file(latest_file)
    if not data:
        raise HTTPException(status_code=404, detail="价格数据加载失败")

    return data


@app.get("/api/prices/{date}")
async def get_prices_by_date(date: str):
    """获取指定日期价格数据"""
    data = load_json_file(f"{date}_simple.json")
    if not data:
        # 尝试完整格式
        data = load_json_file(f"{date}.json")
    if not data:
        raise HTTPException(status_code=404, detail=f"无 {date} 价格数据")
    return data


@app.get("/api/prices/dates")
async def get_available_dates():
    """获取可用日期列表"""
    if not os.path.exists(DATA_DIR):
        return {"dates": [], "latest": None}

    files = [f for f in os.listdir(DATA_DIR) if f.endswith("_simple.json")]
    dates = [f.replace("_simple.json", "") for f in files]
    dates.sort(reverse=True)

    return {
        "dates": dates,
        "latest": dates[0] if dates else None,
    }


# ═══════════════════════════════════════════════════════════════
# 新闻 API
# ═══════════════════════════════════════════════════════════════

@app.get("/api/news")
async def get_news(
    category: Optional[str] = None,
    source: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
):
    """获取新闻列表"""
    data = load_json_file("news.json")
    if not data:
        # 返回空数据而不是报错
        return {"total": 0, "items": []}

    items = data.get("items", [])

    # 过滤
    if category:
        items = [i for i in items if i.get("category") == category]
    if source:
        items = [i for i in items if i.get("source") == source]

    # 分页
    total = len(items)
    items = items[offset:offset + limit]

    return {"total": total, "items": items}


# ═══════════════════════════════════════════════════════════════
# 知识库 API
# ═══════════════════════════════════════════════════════════════

@app.get("/api/knowledge")
async def get_knowledge(
    category: Optional[str] = None,
    limit: int = 20,
):
    """获取知识列表"""
    data = load_json_file("knowledge.json")
    if not data:
        return []

    items = data.get("items", [])

    # 过滤
    if category:
        items = [i for i in items if i.get("category") == category]

    # 限制数量
    items = items[:limit]

    return items


# ═══════════════════════════════════════════════════════════════
# 采购建议 API
# ═══════════════════════════════════════════════════════════════

@app.get("/api/advice")
async def get_advice():
    """获取采购建议"""
    # 返回模拟数据
    return [
        {
            "id": "a1",
            "title": "白鹅绒价格持续上行，建议观望",
            "content": "近30日白鹅绒95%累计涨幅达4.2%，当前处于近90日高位。建议等待回调机会，或考虑分批采购以分散风险。",
            "category": "鹅绒",
            "priority": "high",
            "createdAt": "2026-05-22",
        },
        {
            "id": "a2",
            "title": "白鸭绒90%出现回落迹象，可适量采购",
            "content": "白鸭绒90%价格连续5日小幅回落，若需求稳定可考虑逢低适量采购。建议关注后续走势，控制库存周期。",
            "category": "鸭绒",
            "priority": "medium",
            "createdAt": "2026-05-22",
        },
        {
            "id": "a3",
            "title": "灰鸭绒价格持平，市场观望情绪浓厚",
            "content": "灰鸭绒各规格价格近期保持稳定，供需两淡。若无紧急需求，可继续观望等待更明确的市场信号。",
            "category": "鸭绒",
            "priority": "low",
            "createdAt": "2026-05-21",
        },
    ]


# ═══════════════════════════════════════════════════════════════
# 启动
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
