"""
统一 AI 服务模块
使用阶跃星辰 StepFun API

所有需要 AI 的功能统一通过此模块调用，确保配置一致。
"""

import os
import json
import re
from typing import Optional, Dict, Any
from dotenv import load_dotenv

# 加载 .env；本地敏感配置可放在被 gitignore 的 .env.local 中覆盖。
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(_PROJECT_ROOT, ".env"))
load_dotenv(os.path.join(_PROJECT_ROOT, ".env.local"), override=True)

# ═══════════════════════════════════════════════════════════════
# AI 配置
# ═══════════════════════════════════════════════════════════════

AI_CONFIG = {
    "API_KEY": os.environ.get("AI_API_KEY", ""),
    "BASE_URL": os.environ.get("AI_BASE_URL", "https://chatapi.stepfun.com/chatapi/v1"),
    "MODEL": os.environ.get("AI_MODEL", "step-3.5-flash"),
    "TEMPERATURE": 0.7,
    "MAX_TOKENS": 2000,
}

AI_FALLBACK_CONFIG = {
    "API_KEY": os.environ.get("AI_FALLBACK_API_KEY", ""),
    "BASE_URL": os.environ.get("AI_FALLBACK_BASE_URL", ""),
    "MODEL": os.environ.get("AI_FALLBACK_MODEL", ""),
}

# 是否已配置
def is_configured() -> bool:
    return bool(AI_CONFIG["API_KEY"] or AI_FALLBACK_CONFIG["API_KEY"])


def _configured_providers() -> list:
    providers = []
    if AI_CONFIG["API_KEY"]:
        providers.append({
            "name": "primary",
            "api_key": AI_CONFIG["API_KEY"],
            "base_url": AI_CONFIG["BASE_URL"],
            "model": AI_CONFIG["MODEL"],
        })
    if AI_FALLBACK_CONFIG["API_KEY"] and AI_FALLBACK_CONFIG["MODEL"]:
        providers.append({
            "name": "fallback",
            "api_key": AI_FALLBACK_CONFIG["API_KEY"],
            "base_url": AI_FALLBACK_CONFIG["BASE_URL"],
            "model": AI_FALLBACK_CONFIG["MODEL"],
        })
    return providers


def _litellm_model(provider: Dict[str, str]) -> str:
    model = provider["model"]
    if provider.get("base_url") and not model.startswith("openai/"):
        return f"openai/{model}"
    return model


# ═══════════════════════════════════════════════════════════════
# 核心 AI 调用
# ═══════════════════════════════════════════════════════════════

def call_ai(prompt: str, system_prompt: str = "", temperature: float = None, max_tokens: int = None) -> Optional[str]:
    """
    调用 AI 模型

    Args:
        prompt: 用户提示
        system_prompt: 系统提示
        temperature: 温度（默认使用配置值）
        max_tokens: 最大 token 数（默认使用配置值）

    Returns:
        AI 返回的文本，失败返回 None
    """
    if not is_configured():
        print("  [AI] 未配置 API Key，跳过 AI 调用")
        return None

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    errors = []
    for provider in _configured_providers():
        try:
            import litellm

            response = litellm.completion(
                model=_litellm_model(provider),
                messages=messages,
                api_key=provider["api_key"],
                api_base=provider["base_url"] or None,
                temperature=temperature if temperature is not None else AI_CONFIG["TEMPERATURE"],
                max_tokens=max_tokens or AI_CONFIG["MAX_TOKENS"],
            )
            content = response.choices[0].message.content
            if content:
                return content.strip()
        except Exception as litellm_error:
            try:
                import httpx

                model = provider["model"]
                if model.startswith("openai/"):
                    model = model.split("/", 1)[1]
                url = f"{provider['base_url'].rstrip('/')}/chat/completions"
                headers = {
                    "Authorization": f"Bearer {provider['api_key']}",
                    "Content-Type": "application/json",
                }
                payload = {
                    "model": model,
                    "messages": messages,
                    "temperature": temperature if temperature is not None else AI_CONFIG["TEMPERATURE"],
                    "max_tokens": max_tokens or AI_CONFIG["MAX_TOKENS"],
                }

                response = httpx.post(url, headers=headers, json=payload, timeout=30.0)
                response.raise_for_status()
                data = response.json()
                content = data["choices"][0]["message"]["content"].strip()
                if content:
                    return content
            except Exception as direct_error:
                errors.append(f"{provider['name']}: litellm={litellm_error}; direct={direct_error}")

    print(f"  [AI] 调用失败: {' | '.join(errors)}")
    return None


def call_ai_json(prompt: str, system_prompt: str = "", temperature: float = None, max_tokens: int = None) -> Optional[Dict[str, Any]]:
    """
    调用 AI 并解析 JSON 返回

    Args:
        prompt: 用户提示（应要求 AI 返回 JSON）
        system_prompt: 系统提示
        temperature: 温度
        max_tokens: 最大 token 数

    Returns:
        解析后的 dict，失败返回 None
    """
    content = call_ai(prompt, system_prompt, temperature, max_tokens)
    if not content:
        return None

    try:
        # 提取 JSON（AI 可能包裹在 ```json ``` 中）
        if "```" in content:
            match = re.search(r'```(?:json)?\s*([\s\S]+?)\s*```', content)
            if match:
                content = match.group(1)

        result = json.loads(content)
        return result

    except json.JSONDecodeError as e:
        print(f"  [AI] JSON 解析失败: {e}")
        print(f"  [AI] 原始返回: {content[:200]}")
        return None


# ═══════════════════════════════════════════════════════════════
# 业务 AI 功能
# ═══════════════════════════════════════════════════════════════

def classify_news(title: str, excerpt: str = "") -> Optional[Dict]:
    """AI 分类新闻：返回 category, excerpt, tags"""
    return call_ai_json(f"""请分析这条羽绒行业新闻，返回 JSON 格式：
{{"category": "行业动态/市场分析/科技前沿/政策法规", "excerpt": "一句话摘要(50字内)", "tags": ["标签1", "标签2"]}}

新闻标题：{title}
{f'内容摘要：{excerpt}' if excerpt else ''}

只返回 JSON，不要其他内容。""")


def extract_knowledge(text: str, source: str = "") -> Optional[Dict]:
    """AI 从文本提取结构化知识"""
    return call_ai_json(f"""请从以下文本中提取羽绒行业知识，返回 JSON 格式：
{{"title": "标题", "content": "内容摘要(200字内)", "category": "行业标准/技术资料/检测方法/政策法规/加工工艺/市场知识", "tags": ["标签1", "标签2"]}}

文本来源：{source}
文本内容：
{text[:2000]}

只返回 JSON，不要其他内容。""")


def generate_purchase_advice(
    feather_type: str,
    spec: int,
    current_price: float,
    fluctuation: float,
    source_prices: Dict[str, float] = None,
    trend_description: str = "",
) -> Optional[Dict]:
    """
    AI 生成采购建议

    Args:
        feather_type: 品类名称（白鸭绒/白鹅绒等）
        spec: 规格（90/80/70等）
        current_price: 当前价格（元/kg）
        fluctuation: 7日涨跌幅（%）
        source_prices: 各源价格
        trend_description: 趋势描述

    Returns:
        {"title": "...", "content": "...", "suggestion": "buy/wait/sell", "confidence": "high/medium/low", "reasons": [...]}
    """
    source_info = ""
    if source_prices:
        parts = [f"{k}: ¥{v}/kg" for k, v in source_prices.items()]
        source_info = f"各数据源价格：{', '.join(parts)}"

    trend_info = f"趋势：{trend_description}" if trend_description else ""

    return call_ai_json(
        f"""你是羽绒行业采购顾问。基于以下数据生成采购建议，返回 JSON 格式：

{{"title": "简短标题", "content": "详细分析(200字内，包含价格走势判断和具体操作建议)", "suggestion": "buy/wait/sell", "confidence": "high/medium/low", "reasons": ["原因1", "原因2"]}}

品类：{feather_type} {spec}%
当前价格：¥{current_price}/kg
7日涨跌幅：{fluctuation}%
{source_info}
{trend_info}

要求：
- suggestion: buy=建议采购, wait=建议观望, sell=建议减少库存
- confidence: 判断信心等级
- reasons: 2-3个具体原因
- 基于数据给出理性分析，不要夸张

只返回 JSON。""",
        system_prompt="你是羽绒行业的资深采购顾问，擅长根据价格走势和市场数据给出专业的采购建议。",
        temperature=0.3,
    )


def generate_market_summary(entries_summary: str) -> Optional[Dict]:
    """
    AI 生成市场行情综述

    Args:
        entries_summary: 价格数据摘要文本

    Returns:
        {"summary": "综述(100字内)", "highlights": ["要点1", "要点2", "要点3"]}
    """
    return call_ai_json(
        f"""你是羽绒行业分析师。基于今日行情数据生成市场综述，返回 JSON 格式：

{{"summary": "今日市场综述(100字内)", "highlights": ["要点1", "要点2", "要点3"]}}

今日行情数据：
{entries_summary}

要求：
- highlights: 3个最值得关注的市场要点
- 语言简洁专业

只返回 JSON。""",
        system_prompt="你是羽绒行业的市场分析师，擅长从价格数据中发现趋势和关键信息。",
        temperature=0.3,
    )


# ═══════════════════════════════════════════════════════════════
# 测试
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print(f"AI 配置状态: {'已配置' if is_configured() else '未配置'}")
    print(f"API Key: {AI_CONFIG['API_KEY'][:10]}..." if is_configured() else "API Key: 未设置")
    print(f"Base URL: {AI_CONFIG['BASE_URL']}")
    print(f"Model: {AI_CONFIG['MODEL']}")

    if is_configured():
        print("\n测试 AI 调用...")
        result = call_ai("请用一句话介绍羽绒行业。")
        print(f"AI 返回: {result}")
