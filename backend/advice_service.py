"""
采购建议生成服务
使用 AI 根据价格数据生成专业采购建议

功能增强：
1. 多维度分析（季节性、同比、供需）
2. 新闻事件关联
3. 图表可视化数据
4. 缓存机制
"""

import os
import json
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any
from dotenv import load_dotenv

# 加载环境变量
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ai_service import is_configured, call_ai_json
from database import get_connection

# ═══════════════════════════════════════════════════════════════
# 缓存机制
# ═══════════════════════════════════════════════════════════════

_advice_cache: Dict[str, Any] = {
    "data": None,
    "timestamp": None,
    "cache_duration": timedelta(hours=1)  # 缓存1小时
}

def _is_cache_valid() -> bool:
    """检查缓存是否有效"""
    if _advice_cache["data"] is None or _advice_cache["timestamp"] is None:
        return False
    return datetime.now() - _advice_cache["timestamp"] < _advice_cache["cache_duration"]

def _get_cached_advices() -> Optional[Dict]:
    """获取缓存的建议"""
    if _is_cache_valid():
        print("[采购建议] 使用缓存数据")
        return _advice_cache["data"]
    return None

def _set_cache(advices: Dict):
    """设置缓存"""
    _advice_cache["data"] = advices
    _advice_cache["timestamp"] = datetime.now()
    print(f"[采购建议] 已缓存 {len(advices.get('advices', []))} 条建议")

# ═══════════════════════════════════════════════════════════════
# 常量映射
# ═══════════════════════════════════════════════════════════════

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

# 季节性参考价格（基于历史数据，单位：元/kg）
SEASONAL_REFERENCE = {
    # 旺季（10月-次年3月）价格较高
    "peak": {
        "FB-WD-90": (380, 420),
        "FB-WG-90": (580, 640),
        "FB-GD-90": (320, 360),
        "FB-GG-90": (500, 560),
    },
    # 淡季（4月-9月）价格较低
    "off_peak": {
        "FB-WD-90": (340, 380),
        "FB-WG-90": (520, 580),
        "FB-GD-90": (280, 320),
        "FB-GG-90": (440, 500),
    },
}

# ═══════════════════════════════════════════════════════════════
# 数据获取函数
# ═══════════════════════════════════════════════════════════════

def get_latest_price_data() -> List[Dict]:
    """从数据库获取最新价格数据"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT MAX(date) as max_date FROM prices")
        row = cursor.fetchone()
        if not row or not row['max_date']:
            return []

        latest_date = row['max_date']

        cursor.execute("""
            SELECT sku, standard, feather_type, specification,
                   unit_price, our_price, fluctuation, year_change, source_count, date
            FROM prices
            WHERE date = ? AND source = 'weighted'
            ORDER BY standard, feather_type, specification DESC
        """, (latest_date,))

        return [dict(row) for row in cursor.fetchall()]


def get_price_history(sku: str, source: str = 'weighted', days: int = 90) -> List[Dict]:
    """获取价格历史（用于趋势分析和图表）"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT date, unit_price, fluctuation, year_change
            FROM prices
            WHERE sku = ? AND source = ?
            ORDER BY date DESC
            LIMIT ?
        """, (sku, source, days))
        return [dict(row) for row in cursor.fetchall()]


def get_related_news(limit: int = 10) -> List[Dict]:
    """获取相关行业新闻"""
    with get_connection() as conn:
        cursor = conn.cursor()
        # 查找与价格、行情、采购相关的新闻
        cursor.execute("""
            SELECT id, title, excerpt, category, source, published_at
            FROM news
            WHERE title LIKE '%价格%'
               OR title LIKE '%行情%'
               OR title LIKE '%采购%'
               OR title LIKE '%羽绒%'
               OR excerpt LIKE '%价格%'
               OR excerpt LIKE '%行情%'
            ORDER BY published_at DESC
            LIMIT ?
        """, (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_year_over_year_data(sku: str) -> Dict:
    """获取同比数据"""
    today = datetime.now()
    one_year_ago = (today - timedelta(days=365)).strftime("%Y-%m-%d")

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT date, unit_price
            FROM prices
            WHERE sku = ? AND source = 'weighted' AND date <= ?
            ORDER BY date DESC
            LIMIT 1
        """, (sku, one_year_ago))
        row = cursor.fetchone()
        if row:
            return {"date": row['date'], "price": row['unit_price']}
        return {}


# ═══════════════════════════════════════════════════════════════
# 分析函数
# ═══════════════════════════════════════════════════════════════

def analyze_seasonality(sku: str, current_price: float) -> Dict:
    """分析季节性因素"""
    month = datetime.now().month
    is_peak_season = month in [10, 11, 12, 1, 2, 3]
    season = "peak" if is_peak_season else "off_peak"

    ref_range = SEASONAL_REFERENCE.get(season, {}).get(sku, (0, 0))
    if ref_range[0] == 0:
        return {"season": "未知", "position": "无法判断", "analysis": ""}

    low, high = ref_range
    mid = (low + high) / 2

    if current_price > high:
        position = "高于季节区间"
        analysis = f"当前价格{current_price:.0f}元/kg高于本季节参考区间({low}-{high}元/kg)，可能存在溢价风险"
    elif current_price < low:
        position = "低于季节区间"
        analysis = f"当前价格{current_price:.0f}元/kg低于本季节参考区间({low}-{high}元/kg)，可能存在采购机会"
    else:
        position = "处于季节区间"
        analysis = f"当前价格{current_price:.0f}元/kg处于本季节正常区间({low}-{high}元/kg)"

    return {
        "season": "旺季" if is_peak_season else "淡季",
        "position": position,
        "analysis": analysis,
        "reference_range": ref_range,
    }


def analyze_trend(history: List[Dict]) -> Dict:
    """分析价格趋势"""
    if len(history) < 7:
        return {"trend": "数据不足", "slope": 0, "volatility": 0}

    # 取最近30天数据
    recent = history[:30]
    prices = [h['unit_price'] for h in recent if h['unit_price']]

    if len(prices) < 7:
        return {"trend": "数据不足", "slope": 0, "volatility": 0}

    # 计算趋势斜率（简单线性）
    n = len(prices)
    x_avg = (n - 1) / 2
    y_avg = sum(prices) / n
    slope = sum((i - x_avg) * (p - y_avg) for i, p in enumerate(prices)) / sum((i - x_avg) ** 2 for i in range(n))

    # 计算波动率
    volatility = (max(prices) - min(prices)) / y_avg * 100 if y_avg > 0 else 0

    # 判断趋势
    daily_change = slope
    if daily_change > 2:
        trend = "快速上涨"
    elif daily_change > 0.5:
        trend = "缓慢上涨"
    elif daily_change < -2:
        trend = "快速下跌"
    elif daily_change < -0.5:
        trend = "缓慢下跌"
    else:
        trend = "横盘震荡"

    return {
        "trend": trend,
        "slope": round(slope, 2),
        "volatility": round(volatility, 2),
        "recent_high": max(prices),
        "recent_low": min(prices),
        "avg_price": round(y_avg, 2),
    }


def generate_chart_data(history: List[Dict], sku: str) -> Dict:
    """生成图表数据"""
    if not history:
        return {"dates": [], "prices": [], "fluctuations": []}

    # 反转使日期升序
    sorted_history = list(reversed(history))

    return {
        "sku": sku,
        "dates": [h['date'] for h in sorted_history],
        "prices": [h.get('unit_price', 0) for h in sorted_history],
        "fluctuations": [h.get('fluctuation', 0) for h in sorted_history],
        "year_changes": [h.get('year_change', 0) for h in sorted_history],
    }


# ═══════════════════════════════════════════════════════════════
# 主函数：生成采购建议
# ═══════════════════════════════════════════════════════════════

def generate_ai_purchase_advices() -> List[Dict]:
    """
    使用 AI 为各品类生成采购建议（增强版）

    Returns:
        List of advice dicts with multi-dimensional analysis
    """
    # 检查缓存
    cached = _get_cached_advices()
    if cached:
        return cached.get('advices', [])

    if not is_configured():
        print("[采购建议] AI 未配置，返回空列表")
        return []

    price_data = get_latest_price_data()
    if not price_data:
        print("[采购建议] 无价格数据")
        return []

    today = datetime.now().strftime("%Y-%m-%d")

    # 聚焦热门品类
    focus_skus = ['FB-WD-90', 'FB-WG-90', 'FB-GD-90', 'FB-GG-90', 'FB-WD-80', 'FB-WG-80']

    # 获取相关新闻
    related_news = get_related_news(limit=5)
    news_summary = []
    for news in related_news[:3]:
        news_summary.append({
            "title": news['title'],
            "source": news['source'],
            "date": news['published_at'],
        })

    # 准备多维度分析数据
    analysis_data = []
    for entry in price_data:
        if entry['sku'] in focus_skus:
            sku = entry['sku']
            current_price = entry['unit_price'] or entry['our_price'] or 0

            # 获取历史数据
            history = get_price_history(sku, days=60)

            # 季节性分析
            seasonal = analyze_seasonality(sku, current_price)

            # 趋势分析
            trend = analyze_trend(history)

            # 同比数据
            yoy = get_year_over_year_data(sku)
            yoy_change = 0
            if yoy and yoy.get('price') and current_price > 0:
                yoy_change = (current_price - yoy['price']) / yoy['price'] * 100

            ft_name = FEATHER_TYPE_NAMES.get(entry['feather_type'], entry['feather_type'])
            analysis_data.append({
                "sku": sku,
                "name": f"{ft_name}{entry['specification']}%",
                "current_price": round(current_price, 2),
                "fluctuation_7d": round(entry['fluctuation'] or 0, 2),
                "yoy_change": round(yoy_change, 2),
                "seasonal": seasonal,
                "trend": trend,
                "chart_data": generate_chart_data(history[:30], sku),
            })

    # 调用 AI 生成综合建议
    prompt = f"""你是羽绒行业资深采购顾问。基于以下多维度分析数据，生成专业采购建议。

今日分析数据：
{json.dumps(analysis_data, ensure_ascii=False, indent=2)}

相关行业新闻：
{json.dumps(news_summary, ensure_ascii=False, indent=2)}

请返回 JSON 格式：
{{
  "market_overview": {{
    "summary": "今日市场综述（150字内，结合新闻事件）",
    "overall_sentiment": "bullish或bearish或neutral",
    "key_factors": ["关键因素1", "关键因素2", "关键因素3"]
  }},
  "advices": [
    {{
      "sku": "SKU代码",
      "title": "简短标题",
      "content": "详细分析（200字内，结合季节性、趋势、同比数据）",
      "suggestion": "buy或wait或sell",
      "confidence": "high或medium或low",
      "reasons": ["原因1", "原因2", "原因3"],
      "target_price": 建议目标价格（数字）,
      "risk_level": "low或medium或high",
      "action_items": ["具体操作建议1", "具体操作建议2"]
    }}
  ]
}}

要求：
- suggestion: buy=建议采购, wait=建议观望, sell=建议减少库存
- 为每个 SKU 生成一条建议
- 结合季节性因素、价格趋势、同比数据综合分析
- 如有相关新闻，需关联分析
- 给出具体可操作的建议
- 只返回 JSON"""

    result = call_ai_json(prompt, temperature=0.3, max_tokens=3000)

    advices = []

    if result:
        # 添加市场综述
        overview = result.get('market_overview', {})
        if overview.get('summary'):
            sentiment_map = {
                'bullish': '看涨',
                'bearish': '看跌',
                'neutral': '中性',
            }
            advices.append({
                'id': f"overview-{today}",
                'type': 'insight',
                'title': f"市场综述 · {sentiment_map.get(overview.get('overall_sentiment'), '中性')}",
                'content': overview['summary'],
                'category': '市场',
                'priority': 'high',
                'createdAt': today,
                'actionable': False,
                'key_factors': overview.get('key_factors', []),
            })

        # 添加各 SKU 建议
        for advice in result.get('advices', []):
            sku = advice.get('sku', '')
            suggestion = advice.get('suggestion', 'wait')
            confidence = advice.get('confidence', 'medium')

            # 查找对应的品类名称和图表数据
            category = '羽绒'
            chart_data = None
            analysis_info = None
            for a in analysis_data:
                if a['sku'] == sku:
                    category = a['name']
                    chart_data = a.get('chart_data')
                    analysis_info = a
                    break

            advice_type = 'recommend' if suggestion == 'buy' else 'warning' if suggestion == 'sell' else 'insight'
            priority = 'high' if confidence == 'high' else 'low' if confidence == 'low' else 'medium'

            advices.append({
                'id': f"{sku}-{today}",
                'type': advice_type,
                'title': advice.get('title', f'{sku} 采购建议'),
                'content': advice.get('content', ''),
                'category': category,
                'priority': priority,
                'createdAt': today,
                'actionable': True,
                'reasons': advice.get('reasons', []),
                'sku': sku,
                'target_price': advice.get('target_price'),
                'risk_level': advice.get('risk_level', 'medium'),
                'action_items': advice.get('action_items', []),
                'chart_data': chart_data,
                'analysis': {
                    'seasonal': analysis_info.get('seasonal') if analysis_info else None,
                    'trend': analysis_info.get('trend') if analysis_info else None,
                    'current_price': analysis_info.get('current_price') if analysis_info else None,
                    'yoy_change': analysis_info.get('yoy_change') if analysis_info else None,
                } if analysis_info else None,
            })

    # 添加新闻关联建议
    if related_news:
        news_titles = [n['title'] for n in related_news[:2]]
        advices.append({
            'id': f"news-{today}",
            'type': 'insight',
            'title': '行业动态关注',
            'content': f"近期需关注：{'; '.join(news_titles)}。建议结合新闻事件评估采购时机。",
            'category': '新闻',
            'priority': 'medium',
            'createdAt': today,
            'actionable': False,
            'related_news': news_summary,
        })

    # 设置缓存
    if advices:
        _set_cache({'advices': advices, 'generated_at': today})

    return advices


def get_cached_advices() -> List[Dict]:
    """获取缓存的采购建议"""
    return generate_ai_purchase_advices()


def get_advice_with_chart(sku: str) -> Dict:
    """获取单个 SKU 的建议和图表数据"""
    advices = generate_ai_purchase_advices()
    for advice in advices:
        if advice.get('sku') == sku:
            return advice
    return {}
