# Backend API for DownInfoAssistant
# FastAPI server to serve unified price data and news

import base64
from fastapi import FastAPI, HTTPException, Query, Depends, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Any, Callable, Optional, List, Dict
from datetime import datetime, timedelta
import json
import os
import hashlib
import hmac
import secrets
import threading
import uuid
from pathlib import Path
import sys

# Add paths for imports
_API_DIR = Path(__file__).parent
_BACKEND_DIR = _API_DIR.parent
_PROJECT_ROOT = _BACKEND_DIR.parent
sys.path.insert(0, str(_BACKEND_DIR))
sys.path.insert(0, str(_PROJECT_ROOT))

# 加载 .env（允许 .env.local 覆盖），让 PORT/ADMIN_PASSWORD/NEWS_* 等环境变量在子模块前生效
try:
    from dotenv import load_dotenv
    load_dotenv(_PROJECT_ROOT / ".env")
    load_dotenv(_PROJECT_ROOT / ".env.local", override=True)
    load_dotenv(_BACKEND_DIR / ".env.local", override=True)
except ImportError:
    pass

# 导入数据库模块
from database import (
    get_connection,
    init_db,
    get_news_url_queue as db_get_news_url_queue,
    get_prices_by_date as db_get_prices,
    get_prices_by_sku as db_get_trend,
    get_latest_date as db_get_latest_date,
    get_available_dates as db_get_dates,
    get_source_latest_dates,
    get_news as db_get_news,
    get_knowledge as db_get_knowledge,
    update_knowledge as db_update_knowledge,
    delete_knowledge as db_delete_knowledge,
    insert_knowledge as db_insert_knowledge,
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
    expose_headers=["X-Site-Auth-Required"],
)

# 数据目录配置（JSON 备份）
DATA_DIR = _BACKEND_DIR / "data"

# ============== 站点访问口令 ==============

SITE_ACCESS_KEY = os.getenv("SITE_ACCESS_KEY", "").strip()
SITE_ACCESS_HINT = os.getenv("SITE_ACCESS_HINT", "获取访问口令，请联系 Ming 管理员").strip()
SITE_ACCESS_TOKEN_TTL_HOURS = int(os.getenv("SITE_ACCESS_TOKEN_TTL_HOURS", "168"))
SITE_ACCESS_TOKEN_SECRET = os.getenv("SITE_ACCESS_TOKEN_SECRET") or hashlib.sha256(
    f"downinfo-site:{SITE_ACCESS_KEY or os.getenv('ADMIN_PASSWORD', 'disabled')}".encode("utf-8")
).hexdigest()


def _sign_site_token(payload: str) -> str:
    return hmac.new(
        SITE_ACCESS_TOKEN_SECRET.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _create_site_token() -> tuple[str, datetime]:
    issued_at = datetime.now()
    payload = f"{int(issued_at.timestamp())}:{secrets.token_urlsafe(12)}"
    encoded = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("utf-8").rstrip("=")
    return f"{encoded}.{_sign_site_token(payload)}", issued_at + timedelta(hours=SITE_ACCESS_TOKEN_TTL_HOURS)


def _verify_site_token(token: str) -> bool:
    try:
        encoded, signature = token.split(".", 1)
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8")
        expected = _sign_site_token(payload)
        if not hmac.compare_digest(signature, expected):
            return False
        issued_at = datetime.fromtimestamp(int(payload.split(":", 1)[0]))
        return datetime.now() - issued_at <= timedelta(hours=SITE_ACCESS_TOKEN_TTL_HOURS)
    except Exception:
        return False


def _site_auth_error() -> JSONResponse:
    return JSONResponse(
        status_code=401,
        content={"detail": "需要站点访问口令"},
        headers={"X-Site-Auth-Required": "1"},
    )


@app.middleware("http")
async def site_access_middleware(request: Request, call_next):
    if not SITE_ACCESS_KEY:
        return await call_next(request)

    if request.method == "OPTIONS":
        return await call_next(request)

    path = request.url.path
    public_paths = {"/api/site-auth/status", "/api/site-auth/login", "/api/health"}
    if path.startswith("/api/") and path not in public_paths:
        token = (request.headers.get("X-Site-Access-Token") or "").strip()
        if not token or not _verify_site_token(token):
            return _site_auth_error()

    return await call_next(request)


# ============== 管理员认证 ==============

# 管理员密码（从环境变量读取，默认为 admin123）
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
ADMIN_TOKEN_TTL_HOURS = int(os.getenv("ADMIN_TOKEN_TTL_HOURS", "24"))
ADMIN_TOKEN_SECRET = os.getenv("ADMIN_TOKEN_SECRET") or hashlib.sha256(
    f"downinfo-admin:{ADMIN_PASSWORD}".encode("utf-8")
).hexdigest()

# 简单的 token 存储（生产环境应使用 Redis 等）
_admin_tokens: Dict[str, datetime] = {}


def _sign_admin_token(payload: str) -> str:
    return hmac.new(
        ADMIN_TOKEN_SECRET.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _create_admin_token() -> str:
    payload = f"{int(datetime.now().timestamp())}:{secrets.token_urlsafe(12)}"
    encoded = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("utf-8").rstrip("=")
    return f"{encoded}.{_sign_admin_token(payload)}"


def _verify_stateless_admin_token(token: str) -> bool:
    try:
        encoded, signature = token.split(".", 1)
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8")
        expected = _sign_admin_token(payload)
        if not hmac.compare_digest(signature, expected):
            return False
        issued_at = datetime.fromtimestamp(int(payload.split(":", 1)[0]))
        return datetime.now() - issued_at <= timedelta(hours=ADMIN_TOKEN_TTL_HOURS)
    except Exception:
        return False


def verify_admin_token(authorization: Optional[str] = Header(None)) -> bool:
    """验证管理员 token"""
    if not authorization:
        raise HTTPException(status_code=401, detail="未提供认证信息")

    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="无效的认证格式")

    token = authorization[7:]  # 去掉 "Bearer " 前缀

    if _verify_stateless_admin_token(token):
        return True

    if token not in _admin_tokens:
        raise HTTPException(status_code=401, detail="无效的 token")

    # 兼容旧的内存 token；新 token 可跨后端重启验证。
    if datetime.now() - _admin_tokens[token] > timedelta(hours=ADMIN_TOKEN_TTL_HOURS):
        del _admin_tokens[token]
        raise HTTPException(status_code=401, detail="token 已过期")

    return True


class LoginRequest(BaseModel):
    password: str


class SiteAccessLoginRequest(BaseModel):
    accessKey: str


@app.get("/api/site-auth/status")
async def site_auth_status():
    """返回站点访问口令开关状态。"""
    return {
        "enabled": bool(SITE_ACCESS_KEY),
        "hint": SITE_ACCESS_HINT or "获取访问口令，请联系 Ming 管理员",
    }


@app.post("/api/site-auth/login")
async def site_auth_login(request: SiteAccessLoginRequest):
    """校验站点访问口令并签发短期 token。"""
    if not SITE_ACCESS_KEY:
        return {"token": "", "expiresAt": None, "enabled": False}

    provided_key = (request.accessKey or "").strip()
    if not provided_key or not hmac.compare_digest(provided_key, SITE_ACCESS_KEY):
        raise HTTPException(status_code=401, detail="访问口令错误")

    token, expires_at = _create_site_token()
    return {
        "token": token,
        "expiresAt": expires_at.isoformat(timespec="seconds"),
        "enabled": True,
    }


class WechatUrlEnqueueRequest(BaseModel):
    text: str
    sourceName: Optional[str] = None
    priority: int = 20


class WechatExporterConfigRequest(BaseModel):
    authKey: str
    baseUrl: Optional[str] = None


class AdminTaskRequest(BaseModel):
    taskType: str
    sources: Optional[str] = None
    hours: int = 48
    limit: int = 20


_ADMIN_TASKS: Dict[str, Dict[str, Any]] = {}
_ADMIN_TASK_LOCK = threading.Lock()
_MAX_ADMIN_TASKS = 50


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _task_public(task: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": task["id"],
        "taskType": task["taskType"],
        "label": task["label"],
        "status": task["status"],
        "progress": task.get("progress", 0),
        "message": task.get("message", ""),
        "startedAt": task.get("startedAt"),
        "finishedAt": task.get("finishedAt"),
        "result": task.get("result"),
        "error": task.get("error"),
        "logs": task.get("logs", [])[-20:],
    }


def _trim_admin_tasks_locked() -> None:
    if len(_ADMIN_TASKS) <= _MAX_ADMIN_TASKS:
        return
    finished = [
        task for task in _ADMIN_TASKS.values()
        if task.get("status") in {"success", "degraded", "failed"}
    ]
    finished.sort(key=lambda task: task.get("finishedAt") or task.get("startedAt") or "")
    for task in finished[: max(0, len(_ADMIN_TASKS) - _MAX_ADMIN_TASKS)]:
        _ADMIN_TASKS.pop(task["id"], None)


def _task_update(task: Dict[str, Any], *, progress: Optional[int] = None, message: Optional[str] = None) -> None:
    with _ADMIN_TASK_LOCK:
        if progress is not None:
            task["progress"] = max(0, min(100, int(progress)))
        if message is not None:
            task["message"] = message
            task.setdefault("logs", []).append({"time": _now_iso(), "message": message})
            task["logs"] = task["logs"][-60:]


def _start_admin_task(
    task_type: str,
    label: str,
    runner: Callable[[Dict[str, Any]], Dict[str, Any]],
) -> Dict[str, Any]:
    with _ADMIN_TASK_LOCK:
        existing = next(
            (
                task for task in _ADMIN_TASKS.values()
                if task.get("taskType") == task_type
                and task.get("label") == label
                and task.get("status") in {"queued", "running"}
            ),
            None,
        )
        if existing:
            existing["message"] = "同类任务正在运行，已继续跟踪现有任务"
            return _task_public(existing)

    task_id = uuid.uuid4().hex[:12]
    task: Dict[str, Any] = {
        "id": task_id,
        "taskType": task_type,
        "label": label,
        "status": "queued",
        "progress": 0,
        "message": "已加入后台任务队列",
        "startedAt": _now_iso(),
        "finishedAt": None,
        "result": None,
        "error": None,
        "logs": [{"time": _now_iso(), "message": "已加入后台任务队列"}],
    }
    with _ADMIN_TASK_LOCK:
        _ADMIN_TASKS[task_id] = task
        _trim_admin_tasks_locked()

    def _run() -> None:
        try:
            _task_update(task, progress=5, message="后台任务已启动")
            with _ADMIN_TASK_LOCK:
                task["status"] = "running"
            result = runner(task)
            status = result.get("status", "success") if isinstance(result, dict) else "success"
            with _ADMIN_TASK_LOCK:
                task["status"] = "failed" if status == "failed" else "degraded" if status == "degraded" else "success"
                task["progress"] = 100
                task["result"] = result
                task["error"] = result.get("error") if isinstance(result, dict) and status == "failed" else None
                task["message"] = (
                    (result.get("message") or result.get("error") or "任务完成")
                    if isinstance(result, dict) else "任务完成"
                )
                task["finishedAt"] = _now_iso()
                task.setdefault("logs", []).append({"time": _now_iso(), "message": task["message"]})
        except Exception as exc:
            with _ADMIN_TASK_LOCK:
                task["status"] = "failed"
                task["progress"] = 100
                task["error"] = str(exc)
                task["message"] = f"任务失败：{exc}"
                task["finishedAt"] = _now_iso()
                task.setdefault("logs", []).append({"time": _now_iso(), "message": task["message"]})

    threading.Thread(target=_run, name=f"admin-task-{task_id}", daemon=True).start()
    return _task_public(task)


def _upsert_env_local(values: Dict[str, str]) -> None:
    """Persist admin-managed local env values without touching committed .env."""
    env_path = _PROJECT_ROOT / ".env.local"
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    keys = set(values.keys())
    written = set()
    next_lines = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            next_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in keys:
            next_lines.append(f"{key}={values[key]}")
            written.add(key)
        else:
            next_lines.append(line)
    for key, value in values.items():
        if key not in written:
            next_lines.append(f"{key}={value}")
    env_path.write_text("\n".join(next_lines).rstrip() + "\n", encoding="utf-8")
    for key, value in values.items():
        os.environ[key] = value
    try:
        import ai_service
        if "AI_API_KEY" in values:
            ai_service.AI_CONFIG["API_KEY"] = values["AI_API_KEY"]
        if "AI_BASE_URL" in values:
            ai_service.AI_CONFIG["BASE_URL"] = values["AI_BASE_URL"]
        if "AI_MODEL" in values:
            ai_service.AI_CONFIG["MODEL"] = values["AI_MODEL"]
        if "AI_FALLBACK_API_KEY" in values:
            ai_service.AI_FALLBACK_CONFIG["API_KEY"] = values["AI_FALLBACK_API_KEY"]
        if "AI_FALLBACK_BASE_URL" in values:
            ai_service.AI_FALLBACK_CONFIG["BASE_URL"] = values["AI_FALLBACK_BASE_URL"]
        if "AI_FALLBACK_MODEL" in values:
            ai_service.AI_FALLBACK_CONFIG["MODEL"] = values["AI_FALLBACK_MODEL"]
    except Exception:
        pass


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

EVENT_KEYWORDS = [
    "羽绒", "鸭绒", "鹅绒", "羽毛", "绒子", "含绒量", "蓬松度",
    "羽绒服", "羽绒被", "羽绒标准", "国标", "RDS", "GB/T", "价格", "行情",
]


# ============== 辅助函数 ==============

def _select_preferred_price_record(records: List[dict]) -> Optional[dict]:
    """同一 SKU 多源记录中优先选择聚合报价。"""
    if not records:
        return None

    def score(record: dict) -> tuple:
        return (
            1 if record.get("source") == "weighted" else 0,
            1 if record.get("our_price") is not None else 0,
            record.get("source_count") or 0,
        )

    return max(records, key=score)


def load_price_data(date_str: str) -> Optional[dict]:
    """从 SQLite 数据库加载指定日期的价格数据"""
    try:
        from database import get_prices_by_date, calculate_fluctuation
        prices = get_prices_by_date(date_str)
        if not prices:
            return None

        # 转换为前端期望的格式
        entries = {}
        grouped_prices: Dict[str, List[dict]] = {}
        for price in prices:
            grouped_prices.setdefault(price["sku"], []).append(price)

        for sku, sku_prices in grouped_prices.items():
            p = _select_preferred_price_record(sku_prices)
            if not p:
                continue

            unit_price = p.get('our_price') or p['unit_price']

            # 实时计算涨跌幅
            fluctuation = calculate_fluctuation(sku, unit_price, date_str, days_ago=7)
            if fluctuation is None:
                fluctuation = 0.0

            source_prices = {}
            for source_record in sku_prices:
                source = source_record.get("source")
                if not source or source == "weighted":
                    continue
                src_unit_price = source_record.get("unit_price", 0)
                # 实时计算各源的涨跌幅
                src_fluctuation = calculate_fluctuation(sku, src_unit_price, date_str, days_ago=7)
                if src_fluctuation is None:
                    src_fluctuation = 0.0
                source_prices[source] = {
                    "unitPrice": src_unit_price,
                    "date": source_record.get("date", date_str),
                    "sevenDayFluctuation": src_fluctuation,
                    "isFallback": False,
                    "fallbackReason": "",
                    "previousUnitPrice": None,
                    "dayChangePct": None,
                    "isOutlier": False,
                }
            entries[sku] = {
                "standard": p['standard'],
                "featherType": p['feather_type'],
                "specification": p['specification'],
                "unitPrice": unit_price,
                "ourPrice": unit_price,
                "algorithm": p.get('algorithm', 'single_source'),
                "sourceCount": p.get('source_count', 1),
                "sourcePrices": source_prices,
                "sevenDayFluctuation": fluctuation,
                "comparedLastYear": p.get('year_change', 0),
                "source": p.get('source', 'unknown')
            }

        # 收集实际有数据的数据源（排除 weighted 合成源）
        actual_sources = sorted({p["source"] for p in prices if p["source"] != "weighted"})

        return {
            "sources": actual_sources,
            "quality": {},
            "entries": entries
        }
    except Exception as e:
        print(f"加载价格数据失败: {e}")
        return None


def load_unified_data(date_str: str) -> Optional[dict]:
    """加载指定日期的统一格式数据（从 SQLite）"""
    return load_price_data(date_str)


def load_simple_data(date_str: str) -> Optional[dict]:
    """加载简化格式数据（从 SQLite）"""
    return load_price_data(date_str)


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


def _format_price_signal(entry: dict) -> str:
    feather = FEATHER_TYPE_NAMES.get(entry.get("featherType", ""), entry.get("featherType", ""))
    spec = entry.get("specification", "")
    price = entry.get("ourPrice") or entry.get("unitPrice") or 0
    change = entry.get("sevenDayFluctuation") or 0
    direction = "上涨" if change > 0 else "回落" if change < 0 else "持平"
    return f"{feather}{spec}% {price:.0f}元/kg，7日{direction}{abs(change):.1f}%"


def _build_market_judgement(entries: Dict[str, dict], news_items: List[dict]) -> dict:
    focus_skus = ["FB-WD-90", "FB-WD-80", "FB-WD-70", "FB-GD-90", "FB-GD-80", "FB-GD-70"]
    focus_entries = [
        {"sku": sku, **entries[sku]}
        for sku in focus_skus
        if sku in entries
    ]

    if not focus_entries:
        return {
            "stance": "neutral",
            "title": "今日行情待观察",
            "summary": "核心服装标鸭绒数据暂不完整，建议等待采集更新后再做采购判断。",
            "reasons": ["核心 SKU 数据不足"],
            "riskFlags": [],
            "updatedAt": datetime.now().isoformat(),
        }

    avg_change = sum(e.get("sevenDayFluctuation") or 0 for e in focus_entries) / len(focus_entries)
    max_up = max(focus_entries, key=lambda e: e.get("sevenDayFluctuation") or 0)
    max_down = min(focus_entries, key=lambda e: e.get("sevenDayFluctuation") or 0)

    algorithms = [e.get("algorithm", "") for e in focus_entries]
    risk_flags = []
    if any("fallback" in algo for algo in algorithms):
        risk_flags.append("存在缺源回补，需关注源站延迟")
    if any("outlier" in algo for algo in algorithms):
        risk_flags.append("存在异常值剔除，建议核对源站原始报价")

    bullish_events = 0
    bearish_events = 0
    for item in news_items:
        direction = item.get("impact_direction")
        if direction == "利多":
            bullish_events += 1
        elif direction == "利空":
            bearish_events += 1

    if avg_change >= 2 or bullish_events > bearish_events + 1:
        stance = "strong"
        title = "今日偏强，采购宜分批锁价"
        suggestion = "核心鸭绒报价偏强，刚需订单建议分批锁定，非急单避免一次性追高。"
    elif avg_change <= -2 or bearish_events > bullish_events + 1:
        stance = "weak"
        title = "今日偏弱，可关注低位采购窗口"
        suggestion = "价格有回落迹象，刚需可分批试探，库存充足者继续等待确认。"
    else:
        stance = "steady"
        title = "今日整体平稳，按需采购为主"
        suggestion = "核心报价波动有限，建议围绕实际订单节奏采购，继续观察事件流变化。"

    reasons = [
        f"核心鸭绒平均7日涨跌幅 {avg_change:+.1f}%",
        f"最强项：{_format_price_signal(max_up)}",
        f"最弱项：{_format_price_signal(max_down)}",
    ]
    if bullish_events or bearish_events:
        reasons.append(f"行情事件流：利多 {bullish_events} 条，利空 {bearish_events} 条")

    return {
        "stance": stance,
        "title": title,
        "summary": suggestion,
        "reasons": reasons,
        "riskFlags": risk_flags,
        "updatedAt": datetime.now().isoformat(),
    }


def _score_existing_news_item(item: dict) -> float:
    """对旧新闻数据做轻量相关性兜底评分。"""
    score = float(item.get("relevance_score") or 0)
    if score > 0:
        return score

    text = f"{item.get('title', '')} {item.get('excerpt', '')} {item.get('content', '')}"
    hits = sum(1 for keyword in EVENT_KEYWORDS if keyword.lower() in text.lower())
    if hits == 0:
        return 0

    authority_bonus = 0
    source = item.get("source", "")
    if any(name in source for name in ["羽绒", "协会", "标准", "海关", "纺织"]):
        authority_bonus = 16

    return min(100, hits * 18 + authority_bonus)


def _filter_market_news(news_items: List[dict], limit: int = 8) -> List[dict]:
    scored = []
    for item in news_items:
        relevance = _score_existing_news_item(item)
        if relevance < 18:
            continue
        item = dict(item)
        if not item.get("relevance_score"):
            item["relevance_score"] = relevance
        scored.append(item)

    scored.sort(
        key=lambda item: (
            item.get("published_at") or "",
            float(item.get("relevance_score") or 0),
        ),
        reverse=True,
    )
    return scored[:limit]


def _derive_event_fields(item: dict) -> dict:
    text = f"{item.get('title', '')} {item.get('excerpt', '')} {item.get('content', '')}"
    event_type = item.get("event_type")
    category = item.get("category")
    if not event_type:
        if any(word in text for word in ["标准", "国标", "GB/T", "政策", "认证", "RDS", "海关"]):
            event_type = "政策标准"
            category = "政策法规"
        elif any(word in text for word in ["价格", "行情", "涨", "跌", "报价", "采购"]):
            event_type = "行情价格"
            category = "市场分析"
        elif any(word in text for word in ["出口", "进口", "订单", "需求", "供给", "库存"]):
            event_type = "供需贸易"
            category = "市场分析"
        elif any(word in text for word in ["检测", "工艺", "蓬松度", "绒子含量", "含绒量"]):
            event_type = "专业知识"
            category = "专业知识"
        else:
            event_type = category or "行业动态"

    targets = item.get("impact_targets")
    if not targets:
        derived_targets = []
        for keyword, target in [
            ("白鸭绒", "白鸭绒"), ("灰鸭绒", "灰鸭绒"), ("白鹅绒", "白鹅绒"),
            ("灰鹅绒", "灰鹅绒"), ("鸭绒", "鸭绒"), ("鹅绒", "鹅绒"),
            ("羽绒", "羽绒行业"), ("羽毛", "羽绒羽毛"),
        ]:
            if keyword in text and target not in derived_targets:
                derived_targets.append(target)
        targets = json.dumps(derived_targets, ensure_ascii=False)

    return {
        "category": category or "行业动态",
        "event_type": event_type,
        "impact_targets": targets,
    }


def _loads_json_list(value) -> List[str]:
    if isinstance(value, list):
        return value
    if not value:
        return []
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return parsed
            return [str(parsed)]
        except Exception:
            return [value]
    return []


def _format_news_item(item: dict, fallback_id: int = 0) -> dict:
    derived = _derive_event_fields(item)
    return {
        "id": str(item.get("id", fallback_id)),
        "title": item.get("title", ""),
        "summary": item.get("excerpt", ""),
        "excerpt": item.get("excerpt", ""),
        "source": item.get("source", ""),
        "url": item.get("source_url", ""),
        "sourceUrl": item.get("source_url", ""),
        "publishedAt": item.get("published_at", ""),
        "category": derived.get("category") or item.get("category", ""),
        "tags": _loads_json_list(item.get("tags", "[]")),
        "relevanceScore": item.get("relevance_score", 0),
        "qualityScore": item.get("quality_score", 0),
        "impactDirection": item.get("impact_direction") or "中性",
        "impactIntensity": item.get("impact_intensity") or "弱",
        "impactTargets": _loads_json_list(derived.get("impact_targets") or item.get("impact_targets")),
        "eventType": derived.get("event_type") or item.get("event_type") or item.get("category", ""),
    }


def _query_news(
    limit: int,
    offset: int = 0,
    category: Optional[str] = None,
    source: Optional[str] = None,
    max_age_hours: Optional[int] = None,
    min_quality: Optional[float] = None,
    min_relevance: Optional[float] = None,
) -> dict:
    clauses = []
    params = []
    if category:
        clauses.append("category = ?")
        params.append(category)
    if source:
        clauses.append("source = ?")
        params.append(source)
    if max_age_hours:
        from information_collector import age_days_for_hours
        cutoff = (datetime.now() - timedelta(days=age_days_for_hours(max_age_hours))).strftime("%Y-%m-%d")
        clauses.append("date(published_at) >= date(?)")
        params.append(cutoff)
    if min_quality is not None:
        clauses.append("COALESCE(quality_score, 0) >= ?")
        params.append(min_quality)
    if min_relevance is not None:
        clauses.append("COALESCE(relevance_score, 0) >= ?")
        params.append(min_relevance)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"SELECT COUNT(*) AS total FROM news {where}", params)
        total = cursor.fetchone()["total"]
        cursor.execute(
            f"""
            SELECT * FROM news
            {where}
            ORDER BY published_at DESC, quality_score DESC, relevance_score DESC, created_at DESC
            LIMIT ? OFFSET ?
            """,
            params + [limit, offset],
        )
        rows = [dict(row) for row in cursor.fetchall()]
    return {"total": total, "rows": rows}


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
    """获取最新价格数据（统一格式）

    策略：取各数据源各自的最新数据，合并展示。即使某源滞后，仍用该源的
    最新可用价格参与综合报价。优先使用 pre-computed 的 weighted 合成记录
    （含正确的 our_price 和 fluctuation），确保综合报价和涨跌幅准确。
    """
    from database import get_source_latest_dates, get_prices_by_date

    source_dates = get_source_latest_dates()
    if not source_dates:
        raise HTTPException(status_code=404, detail="暂无价格数据")

    # 加载各源的最新原始价格 + weighted 合成记录
    raw_prices: List[dict] = []
    for source, date in source_dates.items():
        prices = get_prices_by_date(date)
        for p in prices:
            # 保留属于当前源的原始记录 + 同日的 weighted 合成记录
            if p.get("source") == source or p.get("source") == "weighted":
                p["_source_date"] = date
                raw_prices.append(p)

    if not raw_prices:
        raise HTTPException(status_code=404, detail="暂无价格数据")

    # 按 SKU 分组
    actual_sources = sorted({p["source"] for p in raw_prices if p["source"] != "weighted"})
    grouped: Dict[str, List[dict]] = {}
    for p in raw_prices:
        grouped.setdefault(p["sku"], []).append(p)

    entries = {}
    for sku, sku_prices in grouped.items():
        # 排除 weighted 记录（它们可能滞后于原始源的最新数据）
        original_prices = [p for p in sku_prices if p.get("source") != "weighted"]
        if not original_prices:
            continue

        # 主记录：用日期最新的源的数据做模板
        best = max(original_prices, key=lambda r: r.get("date", ""))
        best_date = best.get("date", best.get("_source_date", ""))

        # 各源价格明细
        source_prices = {}
        source_prices_list = []
        for sr in original_prices:
            src_name = sr.get("source", "")
            src_unit_price = sr.get("unit_price", 0)
            # 实时计算各源的涨跌幅
            from database import calculate_fluctuation
            src_fluctuation = calculate_fluctuation(sku, src_unit_price, best_date, days_ago=7)
            if src_fluctuation is None:
                src_fluctuation = 0.0
            sp = {
                "unitPrice": src_unit_price,
                "date": sr.get("date", sr.get("_source_date", "")),
                "sevenDayFluctuation": src_fluctuation,
                "isFallback": False,
                "fallbackReason": "",
                "previousUnitPrice": None,
                "dayChangePct": None,
                "isOutlier": False,
            }
            source_prices[src_name] = sp
            source_prices_list.append(sp["unitPrice"])

        # 综合报价 = 各源最新价格的简单均价
        our_price = round(sum(source_prices_list) / len(source_prices_list), 2)

        # 实时计算涨跌幅（不依赖存储值，一劳永逸解决涨跌幅问题）
        fluctuation = calculate_fluctuation(sku, our_price, best_date, days_ago=7)
        if fluctuation is None:
            fluctuation = 0.0

        entries[sku] = {
            "standard": best["standard"],
            "featherType": best["feather_type"],
            "specification": best["specification"],
            "unitPrice": our_price,
            "ourPrice": our_price,
            "algorithm": "multi_source_avg" if len(source_prices) > 1 else "single_source",
            "sourceCount": len(source_prices),
            "sourcePrices": source_prices,
            "sevenDayFluctuation": fluctuation,
            "comparedLastYear": best.get("year_change", 0),
            "source": best.get("source", ""),
            "date": best.get("date", ""),
        }

    return {
        "date": max(source_dates.values()),
        "sources": actual_sources,
        "quality": {},
        "entries": entries
    }


@app.get("/api/prices/snapshot")
async def get_price_snapshot():
    """获取价格快照（首页卡片展示）

    日期策略：所有展示数据的日期不超过今天。
    - 唐贸羽绒城、中国羽绒信息网等周更数据可能提前给出未来日期
    - 这些数据应视为今天的数据，不展示未来日期
    """
    from database import get_source_latest_dates, get_prices_by_date

    # 获取今天日期
    today = datetime.now().strftime("%Y-%m-%d")

    source_dates = get_source_latest_dates()
    if not source_dates:
        return []

    # 约束日期不超过今天
    constrained_dates = {}
    for source, date in source_dates.items():
        if date > today:
            # 未来日期约束为今天
            constrained_dates[source] = today
        else:
            constrained_dates[source] = date

    # 加载各源的最新原始价格（包括 weighted，用于获取 fluctuation）
    raw_prices: List[dict] = []
    weighted_prices: List[dict] = []  # 单独存储 weighted 数据
    for source, date in constrained_dates.items():
        prices = get_prices_by_date(date)
        for p in prices:
            if p.get("source") == source:
                p["_source_date"] = date
                raw_prices.append(p)
            elif p.get("source") == "weighted":
                # weighted 数据也加载，用于获取 fluctuation
                weighted_prices.append(p)

    if not raw_prices:
        return []

    # 按 SKU 分组（包含 weighted 数据）
    grouped: Dict[str, List[dict]] = {}
    for p in raw_prices + weighted_prices:
        grouped.setdefault(p["sku"], []).append(p)

    # 主要 SKU 列表（首页展示）
    display_skus = [
        "FB-WG-95", "FB-WG-90", "FB-WG-80",
        "FB-WD-95", "FB-WD-90", "FB-WD-80", "FB-WD-70",
        "FB-GD-90", "FB-GD-80",
        "FB-GG-90", "FB-GG-80",
    ]

    snapshots = []
    for sku in display_skus:
        if sku not in grouped:
            continue
        sku_prices = grouped[sku]
        # 只用原始源，不用 weighted（避免使用滞后数据）
        orig = [p for p in sku_prices if p.get("source") != "weighted"]
        if not orig:
            continue
        best = max(orig, key=lambda r: r.get("date", ""))

        # 多源均价
        avg_price = round(sum(p.get("unit_price", 0) for p in orig) / len(orig), 2)

        # 实时计算涨跌幅（不依赖存储值，一劳永逸解决涨跌幅问题）
        from database import calculate_fluctuation
        change = calculate_fluctuation(sku, avg_price, today, days_ago=7)
        if change is None:
            change = 0.0

        trend = "up" if change > 0 else "down" if change < 0 else "stable"

        snapshots.append({
            "sku": sku,
            "standard": best.get("standard", ""),
            "standardName": STANDARD_NAMES.get(best.get("standard", ""), ""),
            "featherType": best.get("feather_type", ""),
            "featherTypeName": FEATHER_TYPE_NAMES.get(best.get("feather_type", ""), ""),
            "specification": best.get("specification", 0),
            "price": avg_price,
            "unitPrice": avg_price,
            "change": change,
            "trend": trend,
            "source": ",".join(sorted(set(p["source"] for p in orig))),
            "date": today,  # 展示日期不超过今天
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

        # 实时计算每个日期的涨跌幅
        from database import calculate_fluctuation

        for date_str in dates:
            prices = get_prices_by_date(date_str)
            p = _select_preferred_price_record([price for price in prices if price['sku'] == sku])
            if p:
                unit_price = p.get('our_price') or p.get('unit_price', 0)
                # 实时计算涨跌幅
                change = calculate_fluctuation(sku, unit_price, date_str, days_ago=7)
                if change is None:
                    change = 0.0
                trend_data.append({
                    "date": date_str,
                    "price": unit_price * 10,  # 万元/吨
                    "unitPrice": unit_price,
                    "change": change
                })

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
            prices_by_sku: Dict[str, List[dict]] = {}
            for price in prices:
                prices_by_sku.setdefault(price['sku'], []).append(price)

            for sku in sku_list:
                if sku in prices_by_sku:
                    p = _select_preferred_price_record(prices_by_sku[sku])
                    if not p:
                        continue
                    unit_price = p.get('our_price') or p.get('unit_price', 0)
                    compare_data[sku].append({
                        "date": date_str,
                        "price": unit_price * 10,
                        "unitPrice": unit_price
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


@app.get("/api/prices/options")
async def get_price_options():
    """获取可用的标准、品类、规格选项（用于品类对比页面的联动选择）"""
    try:
        with get_connection() as conn:
            cursor = conn.cursor()

            # 查询所有存在的 standard, feather_type, specification 组合
            cursor.execute("""
                SELECT DISTINCT standard, feather_type, specification
                FROM prices
                WHERE standard IS NOT NULL AND feather_type IS NOT NULL AND specification IS NOT NULL
                ORDER BY standard, feather_type, specification
            """)
            rows = [dict(row) for row in cursor.fetchall()]

            # 构建标准 -> 品类 -> 规格的映射
            standard_map: Dict[str, Dict[str, List[int]]] = {}
            for row in rows:
                std = row["standard"]
                ft = row["feather_type"]
                spec = row["specification"]

                # 跳过原料类型（RD/RF）
                if std in ("RD", "RF"):
                    continue

                if std not in standard_map:
                    standard_map[std] = {}
                if ft not in standard_map[std]:
                    standard_map[std][ft] = []
                if spec not in standard_map[std][ft]:
                    standard_map[std][ft].append(spec)

            # 对规格排序
            for std in standard_map:
                for ft in standard_map[std]:
                    standard_map[std][ft].sort(reverse=True)

            # 查询原料类型与产区的映射
            cursor.execute("""
                SELECT DISTINCT standard, feather_type
                FROM prices
                WHERE standard IN ('RD', 'RF')
                ORDER BY standard, feather_type
            """)
            raw_rows = [dict(row) for row in cursor.fetchall()]

            raw_map: Dict[str, List[str]] = {}
            for row in raw_rows:
                raw_type = row["standard"]
                region = row["feather_type"]
                if raw_type not in raw_map:
                    raw_map[raw_type] = []
                if region not in raw_map[raw_type]:
                    raw_map[raw_type].append(region)

            # 对产区排序
            for raw_type in raw_map:
                raw_map[raw_type].sort()

            return {
                "standards": standard_map,
                "rawMaterials": raw_map,
                "standardNames": STANDARD_NAMES,
                "featherTypeNames": FEATHER_TYPE_NAMES,
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取选项失败: {e}")


@app.get("/api/prices/sources/freshness")
async def get_source_freshness():
    """获取各数据源最新日期，用于前端显示数据时效性"""
    source_dates = get_source_latest_dates()
    source_labels = {
        "cn_down": "羽绒金网",
        "cfd": "中国羽绒信息网",
        "downmall": "唐贸羽绒城",
    }
    return {
        "latest": get_latest_price_date(),
        "sources": [
            {
                "key": key,
                "label": source_labels.get(key, key),
                "latest_date": source_dates.get(key, ""),
            }
            for key in ["cn_down", "cfd", "downmall"]
        ]
    }


@app.get("/api/market/overview")
async def get_market_overview():
    """首页今日判断：综合行情、采购结论、关键事件。"""
    latest_date = get_latest_price_date()
    entries = {}
    if latest_date:
        data = load_simple_data(latest_date) or load_unified_data(latest_date)
        entries = data.get("entries", {}) if data else {}

    news_items = _filter_market_news(db_get_news(limit=50), limit=8)
    judgement = _build_market_judgement(entries, news_items)

    events = []
    for item in news_items[:6]:
        events.append(_format_news_item(item))

    return {
        "date": latest_date,
        "judgement": judgement,
        "events": events,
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
    source: Optional[str] = Query(default=None, description="新闻来源"),
    maxAgeHours: Optional[int] = Query(default=None, ge=1, le=8760, description="只返回最近 N 小时内新闻"),
    minQuality: Optional[float] = Query(default=None, ge=0, le=100, description="最低质量分"),
    minRelevance: Optional[float] = Query(default=None, ge=0, le=100, description="最低相关性分"),
    search: Optional[str] = Query(default=None, description="搜索关键词"),
    days: Optional[int] = Query(default=None, ge=1, le=30, description="兼容 Collector 查询的最近 N 天"),
    useCollector: bool = Query(default=False, description="显式读取 DownInfoCollector 数据库")
):
    """获取新闻列表。

    默认读取本项目生产新闻库，保证前台展示使用已入库、已评分、可追踪的内容。
    只有显式 useCollector=true 或搜索时，才读取 DownInfoCollector 作为补充查询。
    """
    if (useCollector or search) and COLLECTOR_DB_AVAILABLE and is_collector_db_available():
        collector_min_relevance = (minRelevance / 100) if minRelevance and minRelevance > 1 else (minRelevance or DEFAULT_MIN_RELEVANCE)
        if search:
            collector_items = search_collector_articles(
                query=search,
                limit=limit,
                min_relevance=collector_min_relevance,
            )
        else:
            collector_items = get_collector_articles(
                limit=limit,
                offset=offset,
                platform=source,
                min_relevance=collector_min_relevance,
                category=category,
                exclude_price=True,
                recency_days=days or 7,
            )

        items = []
        seen_titles = set()
        for item in collector_items:
            title = item.get("title", "")
            if title in seen_titles:
                continue
            seen_titles.add(title)
            tags = _loads_json_list(item.get("tags", []))
            items.append({
                "id": str(item.get("id", "")),
                "title": title,
                "summary": item.get("summary", ""),
                "excerpt": item.get("summary", ""),
                "source": item.get("source", ""),
                "url": item.get("url", ""),
                "sourceUrl": item.get("url", ""),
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
        return {"total": len(items), "items": items, "source": "downinfo_collector"}

    if not maxAgeHours and not days:
        maxAgeHours = int(os.environ.get('NEWS_FRESH_HOURS', '48'))
    if days and not maxAgeHours:
        maxAgeHours = days * 24

    result = _query_news(
        limit=limit,
        offset=offset,
        category=category,
        source=source,
        max_age_hours=maxAgeHours,
        min_quality=minQuality,
        min_relevance=minRelevance,
    )
    items = [_format_news_item(item, i) for i, item in enumerate(result["rows"])]
    return {
        "total": result["total"],
        "items": items
    }


@app.get("/api/information/status")
async def get_information_status():
    """信息展示与采集质量概览。"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) AS total FROM news")
        total_news = cursor.fetchone()["total"]
        from information_collector import age_days_for_hours
        fresh_hours = int(os.environ.get('NEWS_FRESH_HOURS', '48'))
        fresh_cutoff = (datetime.now() - timedelta(days=age_days_for_hours(fresh_hours))).strftime("%Y-%m-%d")
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM news
            WHERE date(published_at) >= date(?)
              AND COALESCE(quality_score, 0) >= 55
              AND COALESCE(relevance_score, 0) >= 45
        """, (fresh_cutoff,))
        fresh_48h = cursor.fetchone()["total"]
        cursor.execute("SELECT COUNT(DISTINCT source) AS total FROM news WHERE source IS NOT NULL AND source != ''")
        source_count = cursor.fetchone()["total"]
        cursor.execute("SELECT COUNT(*) AS total FROM knowledge")
        total_knowledge = cursor.fetchone()["total"]
        cursor.execute("SELECT MAX(created_at) AS latest FROM news")
        latest_collect = cursor.fetchone()["latest"]
        cursor.execute("""
            SELECT category, COUNT(*) AS count
            FROM news
            GROUP BY category
            ORDER BY count DESC
            LIMIT 8
        """)
        categories = [dict(row) for row in cursor.fetchall()]
        cursor.execute("""
            SELECT source, COUNT(*) AS count, ROUND(AVG(quality_score), 1) AS avgQuality
            FROM news
            WHERE source IS NOT NULL AND source != ''
            GROUP BY source
            ORDER BY count DESC
            LIMIT 8
        """)
        sources = [dict(row) for row in cursor.fetchall()]
        cursor.execute("""
            SELECT source, COUNT(*) AS count, ROUND(AVG(quality_score), 1) AS avgQuality
            FROM news
            WHERE date(published_at) >= date(?)
              AND source IS NOT NULL AND source != ''
            GROUP BY source
            ORDER BY count DESC
            LIMIT 8
        """, (fresh_cutoff,))
        fresh_sources = [dict(row) for row in cursor.fetchall()]
        cursor.execute("""
            SELECT ROUND(AVG(quality_score), 1) AS avg_quality,
                   ROUND(AVG(relevance_score), 1) AS avg_relevance
            FROM news
        """)
        score_row = dict(cursor.fetchone())

    return {
        "newsTotal": total_news,
        "fresh48hTotal": fresh_48h,
        "knowledgeTotal": total_knowledge,
        "sourceCount": source_count,
        "latestCollectedAt": latest_collect,
        "avgQuality": score_row.get("avg_quality") or 0,
        "avgRelevance": score_row.get("avg_relevance") or 0,
        "categories": categories,
        "sources": sources,
        "freshSources": fresh_sources,
    }


@app.get("/api/information/health")
async def get_information_health(hours: int = Query(default=48, ge=1, le=168)):
    """实时信息聚合健康门禁。"""
    try:
        from realtime_pipeline import check_pipeline_health
        return check_pipeline_health(hours=hours)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"信息聚合健康检查失败: {e}")


@app.get("/api/news/{news_id}")
async def get_news_detail(news_id: str):
    """获取单条新闻详情。默认优先读取本项目生产新闻库。"""
    try:
        news_id_int = int(news_id)
    except ValueError:
        news_id_int = None

    if news_id_int is not None:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM news WHERE id = ?", (news_id_int,))
            row = cursor.fetchone()

        if row:
            item = dict(row)
            tags = _loads_json_list(item.get("tags", "[]"))
            return {
                "id": str(item.get("id", "")),
                "title": item.get("title", ""),
                "content": item.get("content") or "",
                "summary": item.get("excerpt", ""),
                "excerpt": item.get("excerpt", ""),
                "category": item.get("category", ""),
                "source": item.get("source", ""),
                "sourceUrl": item.get("source_url", ""),
                "publishedAt": item.get("published_at", ""),
                "tags": tags,
                "qualityScore": item.get("quality_score", 0),
                "relevanceScore": item.get("relevance_score", 0),
                "impactDirection": item.get("impact_direction") or "中性",
                "impactIntensity": item.get("impact_intensity") or "弱",
                "eventType": item.get("event_type") or item.get("category", ""),
            }

    if COLLECTOR_DB_AVAILABLE and is_collector_db_available():
        article = get_article_by_id(news_id)
        if article:
            tags = _loads_json_list(article.get("tags", []))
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

    raise HTTPException(status_code=404, detail="新闻不存在")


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
    try:
        sys.path.insert(0, str(_BACKEND_DIR))
        from advice_service import generate_ai_purchase_advices

        advices = generate_ai_purchase_advices()
        # AI 未配置 / AI 返回空 / 价格数据缺失时，回退到规则建议
        if not advices:
            advices = _get_rule_based_advices()
        return advices

    except Exception as e:
        print(f"AI 建议生成失败: {e}")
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
    limit: int = Query(default=7, ge=1, le=100)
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


@app.get("/api/admin/knowledge")
async def admin_get_knowledge(
    category: Optional[str] = Query(default=None, description="知识分类"),
    authorization: Optional[str] = Header(None)
):
    """管理员获取全部知识条目"""
    verify_admin_token(authorization)
    knowledge_items = db_get_knowledge(category=category, limit=1000)

    items = []
    for item in knowledge_items:
        tags = item.get("tags", "[]")
        if isinstance(tags, str):
            try:
                tags = json.loads(tags)
            except:
                tags = []

        items.append({
            "id": item.get("id"),
            "title": item.get("title", ""),
            "content": item.get("content", ""),
            "category": item.get("category", ""),
            "tags": tags,
            "source": item.get("source", ""),
            "source_url": item.get("source_url", ""),
            "updated_at": item.get("updated_at", ""),
            "created_at": item.get("created_at", ""),
        })

    return items


@app.post("/api/admin/knowledge")
async def admin_create_knowledge(
    request: Request,
    authorization: Optional[str] = Header(None)
):
    """管理员创建知识条目"""
    verify_admin_token(authorization)
    body = await request.json()
    kid = db_insert_knowledge(body)
    return {"id": kid, "message": "创建成功"}


@app.put("/api/admin/knowledge/{kid}")
async def admin_update_knowledge(
    kid: int,
    request: Request,
    authorization: Optional[str] = Header(None)
):
    """管理员更新知识条目"""
    verify_admin_token(authorization)
    body = await request.json()
    updated = db_update_knowledge(kid, body)
    if not updated:
        raise HTTPException(status_code=404, detail="条目不存在")
    return {"message": "更新成功"}


@app.delete("/api/admin/knowledge/{kid}")
async def admin_delete_knowledge(
    kid: int,
    authorization: Optional[str] = Header(None)
):
    """管理员删除知识条目"""
    verify_admin_token(authorization)
    deleted = db_delete_knowledge(kid)
    if not deleted:
        raise HTTPException(status_code=404, detail="条目不存在")
    return {"message": "删除成功"}


@app.post("/api/admin/knowledge/batch-import")
async def admin_batch_import_knowledge(
    request: Request,
    authorization: Optional[str] = Header(None)
):
    """批量导入知识条目"""
    verify_admin_token(authorization)
    body = await request.json()
    items = body.get("items", [])
    if not isinstance(items, list):
        raise HTTPException(status_code=400, detail="items 需为数组")
    imported = 0
    errors = []
    for i, item in enumerate(items):
        try:
            db_insert_knowledge(item)
            imported += 1
        except Exception as e:
            errors.append(f"第{i+1}条: {str(e)}")
    return {
        "imported": imported,
        "total": len(items),
        "errors": errors,
    }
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
    status: Optional[str] = Query(default=None, description="状态: active, pending, all"),
    refresh_metrics: bool = Query(default=False, description="是否先刷新信源指标")
):
    """获取信息源列表"""
    try:
        from source_discovery import get_active_sources, get_all_sources, get_pending_sources, init_source_table, sync_source_metrics_from_news

        init_source_table()
        if refresh_metrics:
            sync_source_metrics_from_news()

        if status == "pending":
            sources = get_pending_sources()
        elif status == "active":
            sources = get_active_sources()
        else:
            sources = get_all_sources()

        source_names = []
        source_task_urls = set()
        for source in sources:
            if source.get("source_type") != "wechat" or not source.get("name"):
                continue
            raw_name = source.get("name") or ""
            normalized = raw_name.replace("微信公众号-", "", 1)
            source_names.append(normalized)
            source_task_urls.add(f"wechat-search://{normalized}")
            source_task_urls.add(f"wechat-search://{raw_name}")
        if source_names:
            urls = list(source_task_urls)
            placeholders = ",".join("?" for _ in urls)
            with get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(f"""
                    SELECT *
                    FROM news_url_queue
                    WHERE task_type = 'source_discovery'
                      AND url IN ({placeholders})
                    ORDER BY updated_at DESC, id DESC
                """, urls)
                latest_tasks = {}
                for row in cursor.fetchall():
                    item = dict(row)
                    source_name = item["url"].replace("wechat-search://", "", 1).replace("微信公众号-", "", 1)
                    latest_tasks.setdefault(source_name, item)

            for source in sources:
                if source.get("source_type") != "wechat":
                    continue
                source_name = (source.get("name") or "").replace("微信公众号-", "", 1)
                source["discovery_task"] = latest_tasks.get(source_name)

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


@app.post("/api/sources/seed-curated")
async def seed_curated_sources():
    """写入精选行业网站与微信公众号信息源。"""
    try:
        from source_discovery import seed_curated_sources as seed_sources
        added = seed_sources()
        return {
            "status": "success",
            "added": added,
            "message": f"已新增精选信息源 {added} 个"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"写入精选源失败: {e}")


def _run_source_maintenance(max_per_seed: int = 2, task: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """补齐基础源、发现候选源、刷新质量指标，并暂停低质量源。"""
    from source_discovery import (
        get_pending_sources,
        maintain_source_health,
        run_discovery,
        seed_curated_sources as seed_sources,
        sync_source_metrics_from_news,
    )

    _task_update(task, progress=15, message="正在补齐精选网站源和重点公众号源") if task else None
    added = seed_sources()

    pending_before = len(get_pending_sources())
    _task_update(task, progress=40, message="正在从高质量种子源发现候选信源") if task else None
    run_discovery(max_per_seed=max(1, min(5, max_per_seed)))
    pending_after = len(get_pending_sources())

    _task_update(task, progress=72, message="正在根据已入库内容刷新信源质量指标") if task else None
    metrics_updated = sync_source_metrics_from_news()

    _task_update(task, progress=88, message="正在暂停长期无效或低质量信源") if task else None
    maintenance = maintain_source_health()

    discovered = max(0, pending_after - pending_before)
    message = (
        f"信源维护完成：补齐精选源 {added} 个，新增候选源 {discovered} 个，"
        f"刷新指标 {metrics_updated} 个，暂停低质量源 {maintenance.get('paused', 0)} 个。"
    )
    return {
        "status": "success",
        "message": message,
        "added": added,
        "discovered": discovered,
        "metricsUpdated": metrics_updated,
        "maintenance": maintenance,
    }


@app.post("/api/sources/{source_id}/approve")
async def approve_source(source_id: int):
    """批准信息源（启用）"""
    try:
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


@app.post("/api/admin/sources/batch")
async def admin_batch_sources(
    request: Request,
    authorization: Optional[str] = Header(None)
):
    """批量操作信息源：approve / reject / delete"""
    verify_admin_token(authorization)
    body = await request.json()
    action = body.get("action")
    ids = body.get("ids", [])
    if action not in ("approve", "reject", "delete"):
        raise HTTPException(status_code=400, detail="action 须为 approve/reject/delete")
    if not isinstance(ids, list) or not ids:
        raise HTTPException(status_code=400, detail="ids 需为非空数组")

    success = 0
    failed = 0
    with get_connection() as conn:
        cursor = conn.cursor()
        for sid in ids:
            try:
                if action == "approve":
                    cursor.execute("UPDATE news_sources SET status = 'active' WHERE id = ?", (sid,))
                elif action == "reject":
                    cursor.execute("UPDATE news_sources SET status = 'rejected' WHERE id = ?", (sid,))
                else:
                    cursor.execute("DELETE FROM news_sources WHERE id = ?", (sid,))
                if cursor.rowcount > 0:
                    success += 1
                else:
                    failed += 1
            except Exception:
                failed += 1
        conn.commit()

    return {"action": action, "success": success, "failed": failed, "total": len(ids)}


# ============== 管理员 API ==============

@app.post("/api/admin/login")
async def admin_login(request: LoginRequest):
    """管理员登录"""
    if request.password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="密码错误")

    # 生成可跨后端重启验证的短期 token
    token = _create_admin_token()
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
        try:
            from source_discovery import init_source_table
            init_source_table()
        except Exception:
            pass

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


@app.post("/api/admin/sources/seed-curated")
async def admin_seed_curated_sources(authorization: Optional[str] = Header(None)):
    """管理员写入精选信息源"""
    verify_admin_token(authorization)
    return await seed_curated_sources()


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


def _run_collect_sources(sources: Optional[str] = None, task: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Run the existing collection flow for one source or the full set."""
    PRICE_SOURCES = {"prices", "cn_down", "cfd", "downmall"}
    src = sources or ""
    results = []

    import subprocess

    if not sources or src in PRICE_SOURCES or src == "all":
        _task_update(task, progress=20, message="正在采集价格数据") if task else None
        cmd = [sys.executable, str(_BACKEND_DIR / "unified_fetcher.py"), "fetch"]
        if src in {"cn_down", "cfd", "downmall"}:
            cmd.extend(["--sources", src])
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(_PROJECT_ROOT))
        tag = src if src in {"cn_down", "cfd", "downmall"} else "价格数据"
        if result.returncode == 0:
            results.append(f"{tag} 采集成功")
        else:
            results.append(f"{tag} 采集失败: {result.stderr[:160]}")

    if not sources or src in {"news", "all"}:
        _task_update(task, progress=50, message="正在采集行业新闻和专业信息") if task else None
        from information_collector import collect_fresh_information
        from ai_service import is_configured
        news_count = len(collect_fresh_information(use_ai=is_configured(), limit=80))
        results.append(f"48小时行业信息采集成功，新增 {news_count} 条")

    if src in {"wechat", "all"}:
        _task_update(task, progress=72, message="正在发现并处理微信公众号文章") if task else None
        from newscrawler_adapter import enqueue_wechat_source_discovery_tasks, process_wechat_queue
        task_result = enqueue_wechat_source_discovery_tasks(limit=30)
        result = process_wechat_queue(limit=10, include_discovery_tasks=True)
        results.append(
            f"微信发现任务新增 {task_result.get('inserted', 0)} 条、重新激活 {task_result.get('reactivated', 0)} 条；"
            f"队列处理 {result['processed']} 条，成功 {result['success']} 条，失败 {result['failed']} 条"
        )

    if not sources or src in {"news", "wechat", "all"}:
        _task_update(task, progress=88, message="正在同步信源质量指标") if task else None
        from source_discovery import sync_source_metrics_from_news
        sync_source_metrics_from_news()

    return {"status": "success", "message": " | ".join(results) if results else "未执行任何采集"}


def _run_wechat_one_click(limit: int = 20, task: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    _task_update(task, progress=25, message="正在从公众号源生成发现任务") if task else None
    from newscrawler_adapter import enqueue_wechat_source_discovery_tasks, process_wechat_queue
    task_result = enqueue_wechat_source_discovery_tasks(limit=max(limit, 20))
    _task_update(task, progress=58, message="正在处理微信文章队列并入库") if task else None
    result = process_wechat_queue(limit=limit, include_discovery_tasks=True)
    _task_update(task, progress=86, message="正在回写公众号源质量指标") if task else None
    from source_discovery import sync_source_metrics_from_news
    sync_source_metrics_from_news()
    message = (
        f"生成发现任务：新增 {task_result.get('inserted', 0)}，重新激活 {task_result.get('reactivated', 0)}；"
        f"处理队列：{result.get('processed', 0)} 条，成功 {result.get('success', 0)}，失败 {result.get('failed', 0)}"
    )
    return {"status": "success", "message": message, "taskResult": task_result, "wechatResult": result}


@app.post("/api/admin/collect")
async def admin_collect_data(
    sources: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(None)
):
    """管理员手动触发数据采集（兼容旧同步入口）。"""
    verify_admin_token(authorization)
    try:
        return _run_collect_sources(sources)

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"采集失败: {e}")


@app.post("/api/admin/tasks")
async def admin_start_task(
    payload: AdminTaskRequest,
    authorization: Optional[str] = Header(None),
):
    """启动后台采集任务，页面通过任务状态 API 观察进度。"""
    verify_admin_token(authorization)
    task_type = (payload.taskType or "").strip()
    if task_type == "pipeline":
        hours = max(1, min(168, payload.hours or 48))

        def _runner(task: Dict[str, Any]) -> Dict[str, Any]:
            _task_update(task, progress=15, message=f"正在运行 {hours} 小时实时信息聚合流水线")
            from realtime_pipeline import run_realtime_pipeline
            result = run_realtime_pipeline(hours=hours)
            inserted = result.get("inserted", 0)
            health = result.get("health") or {}
            result["message"] = (
                f"流水线完成：新增 {inserted} 条；"
                f"{'健康状态正常' if health.get('ok') else '健康检查有警告'}"
            )
            return result

        return _start_admin_task("pipeline", f"全流程采集 ({hours}h)", _runner)

    if task_type == "collect":
        sources = payload.sources or "all"
        return _start_admin_task(
            "collect",
            f"分源采集：{sources}",
            lambda task: _run_collect_sources(sources, task=task),
        )

    if task_type == "wechat":
        limit = max(1, min(50, payload.limit or 20))
        return _start_admin_task(
            "wechat",
            f"微信公众号一键采集 ({limit} 条)",
            lambda task: _run_wechat_one_click(limit=limit, task=task),
        )

    if task_type == "source":
        source = (payload.sources or "").strip()
        if not source:
            raise HTTPException(status_code=400, detail="source 任务需要 sources 参数")

        def _runner(task: Dict[str, Any]) -> Dict[str, Any]:
            _task_update(task, progress=20, message=f"正在立即执行调度源：{source}")
            from scheduler import run_collection_job
            result = run_collection_job(source)
            result.setdefault("message", f"{source} 采集任务已执行")
            return result

        return _start_admin_task("source", f"立即采集：{source}", _runner)

    if task_type == "source_maintenance":
        limit = max(1, min(5, payload.limit or 2))
        return _start_admin_task(
            "source_maintenance",
            "信源自动维护",
            lambda task: _run_source_maintenance(max_per_seed=limit, task=task),
        )

    raise HTTPException(status_code=400, detail=f"未知任务类型: {task_type}")


@app.get("/api/admin/tasks")
async def admin_list_tasks(
    limit: int = Query(default=10, ge=1, le=50),
    authorization: Optional[str] = Header(None),
):
    """查看最近后台任务。"""
    verify_admin_token(authorization)
    with _ADMIN_TASK_LOCK:
        tasks = sorted(_ADMIN_TASKS.values(), key=lambda item: item.get("startedAt", ""), reverse=True)
        return {"tasks": [_task_public(task) for task in tasks[:limit]]}


@app.get("/api/admin/tasks/{task_id}")
async def admin_get_task(
    task_id: str,
    authorization: Optional[str] = Header(None),
):
    """查看单个后台任务状态。"""
    verify_admin_token(authorization)
    with _ADMIN_TASK_LOCK:
        task = _ADMIN_TASKS.get(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="任务不存在")
        return _task_public(task)


@app.post("/api/admin/realtime/run")
async def admin_run_realtime_pipeline(
    hours: int = Query(default=48, ge=1, le=168),
    authorization: Optional[str] = Header(None),
):
    """运行生产实时信息聚合流水线。"""
    verify_admin_token(authorization)
    try:
        from realtime_pipeline import run_realtime_pipeline
        return run_realtime_pipeline(hours=hours)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"实时聚合失败: {e}")


@app.get("/api/admin/realtime/health")
async def admin_get_realtime_health(
    hours: int = Query(default=48, ge=1, le=168),
    authorization: Optional[str] = Header(None),
):
    """查看生产实时信息聚合健康状态。"""
    verify_admin_token(authorization)
    try:
        from realtime_pipeline import check_pipeline_health
        return check_pipeline_health(hours=hours)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"实时聚合健康检查失败: {e}")


@app.post("/api/admin/sources/maintain")
async def admin_maintain_sources(authorization: Optional[str] = Header(None)):
    """根据信源健康日志自动暂停低质量/长期无新内容信源。"""
    verify_admin_token(authorization)
    try:
        from source_discovery import maintain_source_health
        result = maintain_source_health()
        return {
            "status": "success",
            "message": f"自动维护完成：暂停 {result.get('paused', 0)} 个低质量源，跳过 {result.get('skipped', 0)} 个",
            "result": result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"信源维护失败: {e}")


@app.post("/api/admin/sources/smart-maintain")
async def admin_smart_maintain(authorization: Optional[str] = Header(None)):
    """一键智能维护：补齐精选源 → 发现候选源 → 高分自动启用 → 淘汰低质量源。"""
    verify_admin_token(authorization)
    try:
        from source_discovery import (
            init_source_table, seed_curated_sources,
            maintain_source_health,
        )

        init_source_table()
        result = {
            "seeded": 0, "discovered": 0, "auto_activated": 0,
            "pending": 0, "maintained": {},
            "activated_names": [], "pending_names": [],
        }

        # 1. 补齐精选源
        result["seeded"] = seed_curated_sources()

        # 2. 发现候选源（同步执行）
        total_discovered = 0
        for seed_url in [
            "http://www.yrjw.com",
            "https://www.cfd.com.cn/",
            "https://www.cnga.org.cn/",
        ]:
            from source_discovery import discover_new_sources
            discovered = discover_new_sources(seed_url, max_sources=5)
            total_discovered += len(discovered)
        result["discovered"] = total_discovered

        # 3. 高分候选源自动启用 + 获取名称
        with get_connection() as conn:
            cursor = conn.cursor()
            # 先获取要启用的源名称
            cursor.execute(
                "SELECT name FROM news_sources WHERE status = 'pending' AND quality_score >= 55"
            )
            names_before = [row["name"] for row in cursor.fetchall()]

            cursor.execute("""
                UPDATE news_sources
                SET status = 'active'
                WHERE status = 'pending' AND quality_score >= 55
            """)
            result["auto_activated"] = cursor.rowcount
            result["activated_names"] = names_before
            conn.commit()

        # 4. 统计剩余待处理 + 获取名称
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) as cnt FROM news_sources WHERE status = 'pending'")
            row = cursor.fetchone()
            result["pending"] = row["cnt"] if row else 0

            cursor.execute(
                "SELECT name FROM news_sources WHERE status = 'pending' ORDER BY created_at DESC LIMIT 20"
            )
            result["pending_names"] = [r["name"] for r in cursor.fetchall()]

        # 5. 自动维护
        mh = maintain_source_health()
        result["maintained"] = {
            "paused": mh.get("paused", 0),
            "reactivated": mh.get("reactivated", 0),
            "kept": mh.get("kept", 0),
        }

        # 6. 生成消息
        parts = []
        if result["seeded"] > 0:
            parts.append(f"补齐 {result['seeded']} 个精选源")
        if result["discovered"] > 0:
            parts.append(f"发现 {result['discovered']} 个新候选源")
        if result["auto_activated"] > 0:
            names_str = "、".join(result["activated_names"][:5])
            suffix = "等" if len(result["activated_names"]) > 5 else ""
            parts.append(f"自动启用 {result['auto_activated']} 个：{names_str}{suffix}")
        if result["maintained"]["paused"] > 0:
            parts.append(f"淘汰 {result['maintained']['paused']} 个低质量源")
        if result["maintained"]["reactivated"] > 0:
            parts.append(f"恢复 {result['maintained']['reactivated']} 个源")

        msg = "；".join(parts) if parts else "当前信源体系健康，无需调整"

        return {
            "status": "success",
            "message": msg,
            "result": result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"智能维护失败: {e}")


class AddSourceRequest(BaseModel):
    name: str
    url: str
    source_type: str = "web"  # web / wechat / rss
    category: str = "行业动态"
    notes: Optional[str] = None


@app.post("/api/admin/sources/add")
async def admin_add_source(payload: AddSourceRequest, authorization: Optional[str] = Header(None)):
    """手动添加新信息源（网站/RSS/公众号）"""
    verify_admin_token(authorization)
    init_db()
    try:
        from source_discovery import add_source_manual
        result = add_source_manual(
            name=payload.name,
            url=payload.url,
            source_type=payload.source_type,
            category=payload.category,
            notes=payload.notes,
        )
        return {"status": "success", **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"添加信息源失败: {e}")


@app.post("/api/admin/wechat/urls")
async def admin_enqueue_wechat_urls(
    payload: WechatUrlEnqueueRequest,
    authorization: Optional[str] = Header(None)
):
    """批量加入微信公众号文章 URL。"""
    verify_admin_token(authorization)
    try:
        from newscrawler_adapter import enqueue_wechat_urls
        result = enqueue_wechat_urls(
            payload.text,
            source_name=payload.sourceName,
            priority=payload.priority,
        )
        return {"status": "success", **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"加入微信 URL 队列失败: {e}")


@app.get("/api/admin/wechat/queue")
async def admin_list_wechat_queue(
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    authorization: Optional[str] = Header(None)
):
    """查看微信文章 URL 队列。"""
    verify_admin_token(authorization)
    init_db()
    return {
        "items": db_get_news_url_queue(status=status, limit=limit)
    }


@app.post("/api/admin/wechat/queue/{item_id}/retry")
async def admin_retry_wechat_queue_item(
    item_id: int,
    authorization: Optional[str] = Header(None),
):
    """重置指定队列项的状态为 pending，用于重试。"""
    verify_admin_token(authorization)
    init_db()
    from database import update_news_url_queue_item
    update_news_url_queue_item(item_id, status="pending", attempts=0, last_error=None)
    return {"status": "success", "message": f"队列项 #{item_id} 已重置为待处理"}


@app.get("/api/admin/wechat/exporter/status")
async def admin_wechat_exporter_status(authorization: Optional[str] = Header(None)):
    """查看 wechat-article-exporter 稳定通道配置状态。"""
    verify_admin_token(authorization)
    try:
        from wechat_exporter_client import exporter_status
        return exporter_status()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"检查微信稳定通道失败: {e}")


@app.post("/api/admin/wechat/exporter/config")
async def admin_save_wechat_exporter_config(
    payload: WechatExporterConfigRequest,
    authorization: Optional[str] = Header(None)
):
    """保存 wechat-article-exporter AuthKey 到 .env.local，并立即校验。"""
    verify_admin_token(authorization)
    auth_key = (payload.authKey or "").strip()
    if not auth_key:
        raise HTTPException(status_code=400, detail="AuthKey 不能为空")
    base_url = (payload.baseUrl or os.getenv("WECHAT_EXPORTER_BASE_URL") or "https://down.mptext.top").strip().rstrip("/")
    if not base_url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="服务地址必须以 http:// 或 https:// 开头")
    try:
        _upsert_env_local({
            "WECHAT_EXPORTER_BASE_URL": base_url,
            "WECHAT_EXPORTER_AUTH_KEY": auth_key,
            "WECHAT_EXPORTER_PREFER": "1",
            "WECHAT_EXPORTER_DOWNLOAD_CONTENT": os.getenv("WECHAT_EXPORTER_DOWNLOAD_CONTENT", "1"),
        })
        from wechat_exporter_client import exporter_status
        return exporter_status()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存微信稳定通道失败: {e}")


@app.post("/api/admin/wechat/process")
async def admin_process_wechat_queue(
    limit: int = Query(default=10, ge=1, le=50),
    authorization: Optional[str] = Header(None)
):
    """处理微信文章 URL 队列；公众号发现任务会先尝试公开搜索近期文章 URL。"""
    verify_admin_token(authorization)
    try:
        from newscrawler_adapter import process_wechat_queue
        return process_wechat_queue(limit=limit, include_discovery_tasks=True)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"处理微信队列失败: {e}")


@app.post("/api/admin/wechat/source-tasks")
async def admin_enqueue_wechat_source_tasks(
    limit: int = Query(default=20, ge=1, le=100),
    authorization: Optional[str] = Header(None)
):
    """把公众号源转成待发现文章 URL 的任务。"""
    verify_admin_token(authorization)
    try:
        from newscrawler_adapter import enqueue_wechat_source_discovery_tasks
        return enqueue_wechat_source_discovery_tasks(limit=limit)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成公众号发现任务失败: {e}")


@app.post("/api/admin/wechat/source-tasks/{source_id}")
async def admin_enqueue_one_wechat_source_task(
    source_id: int,
    authorization: Optional[str] = Header(None)
):
    """把指定公众号源转成文章发现任务。"""
    verify_admin_token(authorization)
    try:
        from newscrawler_adapter import enqueue_news_urls
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM news_sources WHERE id = ?", (source_id,))
            source = cursor.fetchone()
            if not source:
                raise HTTPException(status_code=404, detail="信息源不存在")
            source = dict(source)
            if source.get("source_type") != "wechat":
                raise HTTPException(status_code=400, detail="只有公众号源可以生成发现任务")
            name = (source.get("name") or "").replace("微信公众号-", "", 1)
            if not name:
                raise HTTPException(status_code=400, detail="公众号名为空")
        result = enqueue_news_urls(
            [f"wechat-search://{name}"],
            platform="wechat",
            priority=20,
            task_type="source_discovery",
        )
        return {"status": "success", "sourceName": name, **result}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成公众号发现任务失败: {e}")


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


# ============== 流水线运行记录 API ==============

@app.get("/api/admin/pipeline/runs")
async def admin_pipeline_runs(
    limit: int = Query(default=20, ge=1, le=100),
    authorization: Optional[str] = Header(None),
):
    """获取最近的流水线运行记录"""
    verify_admin_token(authorization)
    try:
        from database import get_pipeline_runs
        return {"runs": get_pipeline_runs(limit=limit)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取流水线记录失败: {e}")


@app.get("/api/admin/pipeline/stats")
async def admin_pipeline_stats(
    days: int = Query(default=7, ge=1, le=90),
    authorization: Optional[str] = Header(None),
):
    """获取流水线运行统计"""
    verify_admin_token(authorization)
    try:
        from database import get_pipeline_stats
        return get_pipeline_stats(days=days)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取流水线统计失败: {e}")


@app.get("/api/admin/pipeline/latest")
async def admin_pipeline_latest(authorization: Optional[str] = Header(None)):
    """获取最近一次流水线运行详情"""
    verify_admin_token(authorization)
    try:
        from database import get_latest_pipeline_run
        run = get_latest_pipeline_run()
        if not run:
            return {"run": None}
        return {"run": run}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取最近运行失败: {e}")


# ============== 配置管理 API ==============

CONFIG_GROUPS: Dict[str, Dict[str, Dict]] = {
    "ai": {
        "AI_BASE_URL": {"type": "text", "label": "AI API Base URL"},
        "AI_MODEL": {"type": "text", "label": "AI 模型"},
        "AI_API_KEY": {"type": "password", "label": "AI API Key"},
    },
    "push": {
        "SMTP_HOST": {"type": "text", "label": "SMTP 服务器"},
        "SMTP_PORT": {"type": "text", "label": "SMTP 端口"},
        "SMTP_USER": {"type": "text", "label": "发件邮箱"},
        "SMTP_PASS": {"type": "password", "label": "SMTP 授权码"},
        "ALERT_EMAIL_TO": {"type": "text", "label": "收件邮箱"},
        "WECHAT_WEBHOOK_URL": {"type": "text", "label": "企业微信 Webhook"},
        "PRICE_ALERT_THRESHOLD": {"type": "number", "label": "预警阈值 (%)"},
    },
    "pipeline": {
        "NEWS_FRESH_HOURS": {"type": "number", "label": "新鲜内容时间窗(小时)"},
        "NEWS_FRESH_LIMIT": {"type": "number", "label": "单次采集上限"},
        "NEWS_FRESH_MIN_RELEVANCE": {"type": "number", "label": "最低相关度"},
        "NEWS_FRESH_MIN_QUALITY": {"type": "number", "label": "最低质量分"},
        "NEWS_AI_ENRICH_LIMIT": {"type": "number", "label": "AI 增强条数上限"},
        "NEWS_HEALTH_MIN_ITEMS": {"type": "number", "label": "健康检查最小条目"},
        "NEWS_HEALTH_MIN_SOURCES": {"type": "number", "label": "健康检查最小信源数"},
        "NEWS_HEALTH_REQUIRE_WECHAT": {"type": "text", "label": "强制要求微信源(1/0)"},
        "NEWS_SOURCE_STALE_DAYS": {"type": "number", "label": "信源过期天数"},
        "NEWS_SOURCE_FAILURE_THRESHOLD": {"type": "number", "label": "信源失败阈值"},
        "NEWS_SOURCE_MIN_QUALITY": {"type": "number", "label": "最低信源质量"},
    },
    "price": {
        "PRICE_ALGORITHM_VERSION": {"type": "text", "label": "价格算法版本"},
        "PRICE_OUTLIER_DAY_CHANGE_THRESHOLD": {"type": "number", "label": "日涨跌幅异常阈值(%)"},
        "PRICE_MISSING_SOURCE_FALLBACK_DAYS": {"type": "number", "label": "缺源回退天数"},
        "PRICE_EXPECTED_SOURCE_LOOKBACK_DAYS": {"type": "number", "label": "预期回看天数"},
    },
}


def _config_read() -> Dict[str, str]:
    """读取当前配置值（优先 os.environ）"""
    result = {}
    for group in CONFIG_GROUPS.values():
        for key in group:
            result[key] = os.environ.get(key, "")
    return result


@app.get("/api/admin/config")
async def admin_get_config(authorization: Optional[str] = Header(None)):
    """获取所有可配置项及其当前值"""
    verify_admin_token(authorization)
    values = _config_read()
    # 脱敏
    masked = {}
    for key, val in values.items():
        for group in CONFIG_GROUPS.values():
            if key in group and group[key].get("type") == "password":
                val = "****" if val else ""
                break
        masked[key] = val
    return {"groups": CONFIG_GROUPS, "values": masked}


@app.put("/api/admin/config")
async def admin_put_config(
    payload: Dict[str, str],
    authorization: Optional[str] = Header(None),
):
    """批量更新配置到 .env.local"""
    verify_admin_token(authorization)
    valid_keys = set()
    for group in CONFIG_GROUPS.values():
        valid_keys.update(group.keys())

    updates = {}
    invalid = []
    for key, val in payload.items():
        if key not in valid_keys:
            invalid.append(key)
            continue
        if val is None or (isinstance(val, str) and not val.strip()):
            continue
        updates[key] = str(val).strip()

    if invalid:
        raise HTTPException(status_code=400, detail=f"未知配置键: {', '.join(invalid)}")

    if not updates:
        return {"status": "noop", "updated": []}

    _upsert_env_local(updates)
    return {"status": "success", "updated": list(updates.keys())}


# ═══════════════════════════════════════════════════════════════
# 采集调度器 API（按数据源独立调度）
# ═══════════════════════════════════════════════════════════════
SOURCE_LABELS = {
    "cn_down": "羽绒金网",
    "cfd": "中国羽绒信息网",
    "downmall": "唐贸羽绒城",
    "golddown": "金绒 Golddown 资讯",
    "knowledge_golddown": "金绒 Golddown 知识",
    "knowledge_wechat": "微信公众号知识",
}

@app.get("/api/admin/collect/schedule")
async def admin_get_schedule(authorization: Optional[str] = Header(None)):
    """获取采集调度配置（按数据源）"""
    verify_admin_token(authorization)
    try:
        from scheduler import get_scheduler_status
        status = get_scheduler_status()
        cfg = status.get("config", {})
        sources_cfg = cfg.get("sources", {})
        last_run_by_source = cfg.get("last_run_by_source", {})
        job_by_source = {job.get("source"): job for job in status.get("jobs", [])}
        source_keys = list(sources_cfg.keys())
        return {
            "enabled": cfg.get("enabled", True),
            "last_run": cfg.get("last_run"),
            "last_run_by_source": last_run_by_source,
            "jobs_running": status.get("running", False),
            "jobs": status.get("jobs", []),
            "sources": [
                {
                    "key": src,
                    "label": SOURCE_LABELS.get(src, src),
                    "enabled": sources_cfg.get(src, {}).get("enabled", True),
                    "cron": sources_cfg.get(src, {}).get("cron", ""),
                    "description": sources_cfg.get(src, {}).get("description", ""),
                    "lastRun": last_run_by_source.get(src),
                    "nextRun": (job_by_source.get(src) or {}).get("next_run"),
                }
                for src in source_keys
            ],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取调度状态失败: {e}")


@app.post("/api/admin/collect/schedule")
async def admin_update_schedule(
    request: Request,
    authorization: Optional[str] = Header(None),
):
    """更新采集调度配置（按数据源）"""
    verify_admin_token(authorization)
    try:
        from scheduler import save_schedule_config, init_scheduler
        body = await request.json()
        sources = body.get("sources", {})

        # Validate cron expressions
        for src, src_cfg in sources.items():
            cron = src_cfg.get("cron", "")
            if cron and not _is_valid_cron(cron):
                raise HTTPException(status_code=400, detail=f"[{src}] cron 格式错误: {cron}")

        cfg = {
            "enabled": body.get("enabled", True),
            "sources": sources,
        }
        save_schedule_config(cfg)
        init_scheduler(str(_PROJECT_ROOT))
        return {"status": "success", "config": cfg}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"更新调度配置失败: {e}")


def _is_valid_cron(cron: str) -> bool:
    """简单校验 cron 表达式（5 段式：分 时 日 月 周）"""
    parts = cron.strip().split()
    if len(parts) != 5:
        return False
    try:
        from apscheduler.triggers.cron import CronTrigger
        CronTrigger.from_crontab(cron)
        return True
    except ImportError:
        allowed = set('0123456789*,-/')
        return all(set(p) <= allowed for p in parts)
    except Exception:
        return False


@app.post("/api/admin/collect/run")
async def admin_run_collection(
    sources: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(None),
):
    """管理员手动触发数据采集（立即执行）"""
    verify_admin_token(authorization)
    try:
        from scheduler import run_collection_job
        return run_collection_job(sources or "")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"手动采集失败: {e}")


# 启动时初始化调度器
try:
    from scheduler import init_scheduler
    init_scheduler(str(_PROJECT_ROOT))
    print("[调度器] 采集调度器已初始化")
except Exception as e:
    print(f"[调度器] 初始化跳过: {e}")


# ============== 人工反馈 API ==============

class FeedbackRequest(BaseModel):
    feedbackType: str
    targetType: str
    targetId: int
    reason: Optional[str] = None


@app.post("/api/admin/feedback")
async def admin_submit_feedback(
    payload: FeedbackRequest,
    authorization: Optional[str] = Header(None),
):
    """提交人工反馈"""
    verify_admin_token(authorization)
    try:
        from feedback_service import save_feedback
        fid = save_feedback(
            feedback_type=payload.feedbackType,
            target_type=payload.targetType,
            target_id=payload.targetId,
            reason=payload.reason,
        )
        return {"id": fid, "message": "反馈已提交"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"提交反馈失败: {e}")


@app.get("/api/admin/feedback")
async def admin_get_feedback(
    feedback_type: Optional[str] = Query(default=None, description="反馈类型: positive/negative"),
    status: Optional[str] = Query(default=None, description="状态: pending/processed"),
    limit: int = Query(default=50, ge=1, le=200),
    authorization: Optional[str] = Header(None),
):
    """查询反馈记录"""
    verify_admin_token(authorization)
    try:
        from feedback_service import get_feedback_by_type
        items = get_feedback_by_type(
            feedback_type=feedback_type,
            status=status,
            limit=limit,
        )
        return {"total": len(items), "items": items}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"查询反馈失败: {e}")


@app.post("/api/admin/feedback/process")
async def admin_process_feedback(authorization: Optional[str] = Header(None)):
    """触发反馈汇总处理：聚合 pending 反馈，更新信息源质量分，写入算法日志"""
    verify_admin_token(authorization)
    try:
        from algorithm_updater import process_pending_feedback
        result = process_pending_feedback()
        return {"status": "success", **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"处理反馈失败: {e}")


# ============== 算法更新日志 API ==============

@app.get("/api/admin/algorithm-log")
async def admin_get_algorithm_log(
    limit: int = Query(default=20, ge=1, le=100),
    authorization: Optional[str] = Header(None),
):
    """查询算法更新日志"""
    verify_admin_token(authorization)
    try:
        from algorithm_updater import get_algorithm_logs
        logs = get_algorithm_logs(limit=limit)
        return {"total": len(logs), "logs": logs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"查询算法日志失败: {e}")


# ============== 仪表盘状态聚合 API ==============

@app.get("/api/admin/dashboard/status")
async def admin_dashboard_status(authorization: Optional[str] = Header(None)):
    """聚合仪表盘状态数据：价格采集、信息采集、知识采集状态"""
    verify_admin_token(authorization)
    try:
        from datetime import timedelta

        with get_connection() as conn:
            cursor = conn.cursor()

            # 价格采集状态
            cursor.execute("SELECT COUNT(*) as count FROM prices")
            price_count = cursor.fetchone()["count"]

            latest_date = None
            cursor.execute("SELECT MAX(date) as max_date FROM prices")
            row = cursor.fetchone()
            if row and row["max_date"]:
                latest_date = row["max_date"]

            # 各源最新日期
            from database import get_source_latest_dates
            source_dates = get_source_latest_dates()

            price_sources = []
            source_labels = {
                "cn_down": "羽绒金网",
                "cfd": "中国羽绒信息网",
                "downmall": "唐贸羽绒城",
            }
            for key in ["cn_down", "cfd", "downmall"]:
                src_date = source_dates.get(key, "")
                price_sources.append({
                    "key": key,
                    "label": source_labels.get(key, key),
                    "latestDate": src_date,
                    "status": "active" if src_date else "inactive",
                })

            # 信息采集状态
            fresh_hours = int(os.environ.get('NEWS_FRESH_HOURS', '48'))
            fresh_cutoff = (datetime.now() - timedelta(hours=fresh_hours)).strftime("%Y-%m-%d")
            cursor.execute(
                """
                SELECT COUNT(*) as total FROM news
                WHERE date(published_at) >= date(?)
                """,
                (fresh_cutoff,),
            )
            fresh_48h = cursor.fetchone()["total"]

            cursor.execute("SELECT COUNT(*) as total FROM news")
            total_news = cursor.fetchone()["total"]

            # 知识采集状态
            week_cutoff = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
            cursor.execute(
                """
                SELECT COUNT(*) as total FROM knowledge
                WHERE date(created_at) >= date(?)
                """,
                (week_cutoff,),
            )
            knowledge_week = cursor.fetchone()["total"]

            cursor.execute("SELECT COUNT(*) as total FROM knowledge")
            total_knowledge = cursor.fetchone()["total"]

            # 微信公众号状态
            wechat_cookie_warning = False
            try:
                from wechat_exporter_client import exporter_status
                exporter = exporter_status()
                wechat_cookie_warning = (
                    exporter.get("configured")
                    and not exporter.get("ok")
                )
            except Exception:
                pass

        # 查询 pending_feedback 数量
        cursor.execute(
            "SELECT COUNT(*) as cnt FROM human_feedback WHERE status = 'pending'"
        )
        pending_feedback = (cursor.fetchone() or {}).get("cnt", 0)

        # 查询 info.active_sources（活跃信息源数量）
        from database import get_source_latest_dates
        cursor.execute(
            "SELECT COUNT(*) as cnt FROM news_sources WHERE status = 'active' AND source_type IN ('web', 'wechat')"
        )
        active_sources = (cursor.fetchone() or {}).get("cnt", 0)

        # 最近一次流水线运行时间
        latest_run = None
        try:
            cursor.execute(
                "SELECT started_at, status FROM pipeline_runs ORDER BY id DESC LIMIT 1"
            )
            run_row = cursor.fetchone()
            if run_row:
                latest_run = {
                    "started_at": run_row["started_at"],
                    "status": run_row["status"],
                }
        except Exception:
            pass

        # 价格源OK判定：有数据且所有活跃源都有最新数据
        price_ok = price_count > 0 and all(
            s["status"] == "active" for s in price_sources
        )
        # 信息OK判定：有48h内容且cookie未过期
        info_ok = fresh_48h > 0 and not wechat_cookie_warning
        # 知识OK判定：有知识条目
        knowledge_ok = total_knowledge > 0

        return {
            "price": {
                "ok": price_ok,
                "count": price_count,
                "latest_date": latest_date,
                "sources": len(price_sources),
            },
            "info": {
                "ok": info_ok,
                "article_count_48h": fresh_48h,
                "active_sources": active_sources,
                "latest_run": latest_run,
            },
            "knowledge": {
                "ok": knowledge_ok,
                "new_this_week": knowledge_week,
            },
            "pending_feedback": pending_feedback,
            "wechat_cookie_expiring": wechat_cookie_warning,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取仪表盘状态失败: {e}")


# ============== 微信公众号扫码登录 API ==============

@app.get("/api/admin/wechat/qrcode")
async def admin_wechat_qrcode(authorization: Optional[str] = Header(None)):
    """返回微信公众号扫码登录URL"""
    verify_admin_token(authorization)
    base_url = os.getenv(
        "WECHAT_EXPORTER_BASE_URL", "https://down.mptext.top"
    ).strip().rstrip("/")
    return {
        "url": f"{base_url}/dashboard/account",
        "baseUrl": base_url,
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", "5182"))
    uvicorn.run(app, host="0.0.0.0", port=port)
