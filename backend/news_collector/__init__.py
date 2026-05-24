"""
羽绒行业新闻采集器
精简版 - 基于 TrendRadar 核心逻辑

功能：
1. 从热榜平台抓取新闻
2. 关键词筛选（羽绒行业相关）
3. AI 智能分类和摘要
4. 存入 SQLite 数据库
"""

import os
import re
import json
import requests
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from pathlib import Path

# 添加父目录到路径
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import insert_news, get_news

# ═══════════════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════════════

# 羽绒行业关键词（核心配置）
DOWN_KEYWORDS = [
    # 核心词汇
    "羽绒", "鹅绒", "鸭绒", "羽毛", "绒子",
    # 产品相关
    "羽绒服", "羽绒被", "羽绒枕", "羽绒服",
    # 行业相关
    "纺织", "服装", "保暖", "填充",
    # 标准认证
    "RDS", "GB/T 14272", "绒子含量", "含绒量",
    # 原料相关
    "白鸭绒", "灰鸭绒", "白鹅绒", "灰鹅绒",
    # 行业企业
    "/波司登|鸭鸭|雪中飞|千仞岗|艾莱依/",
]

# 过滤词（排除不相关内容）
FILTER_WORDS = [
    "震惊", "必看", "热搜", "网红", "直播带货",
]

# 热榜平台配置
PLATFORMS = [
    {"id": "toutiao", "name": "今日头条"},
    {"id": "baidu", "name": "百度热搜"},
    {"id": "weibo", "name": "微博"},
    {"id": "zhihu", "name": "知乎"},
]

# API 地址
NEWS_API_URL = "https://newsnow.busiyi.world/api/s"

# AI 配置
AI_CONFIG = {
    "MODEL": "deepseek/deepseek-chat",
    "API_KEY": os.environ.get("AI_API_KEY", ""),
    "TEMPERATURE": 0.7,
    "MAX_TOKENS": 1000,
}


# ═══════════════════════════════════════════════════════════════
# 数据获取
# ═══════════════════════════════════════════════════════════════

def fetch_platform_data(platform_id: str, timeout: int = 10) -> Optional[List[Dict]]:
    """从指定平台获取热榜数据"""
    url = f"{NEWS_API_URL}?id={platform_id}&latest"
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        "Accept": "application/json",
    }

    try:
        response = requests.get(url, headers=headers, timeout=timeout)
        response.raise_for_status()
        data = response.json()

        if data.get("status") in ["success", "cache"]:
            return data.get("data", [])
        return None
    except Exception as e:
        print(f"  ✗ {platform_id} 获取失败: {e}")
        return None


def fetch_all_platforms() -> List[Dict]:
    """获取所有平台的新闻"""
    all_news = []

    print("开始采集热榜数据...")
    for platform in PLATFORMS:
        data = fetch_platform_data(platform["id"])
        if data:
            print(f"  ✓ {platform['name']}: {len(data)} 条")
            for item in data:
                item["platform"] = platform["name"]
                item["platform_id"] = platform["id"]
            all_news.extend(data)

    print(f"共采集 {len(all_news)} 条原始数据")
    return all_news


# ═══════════════════════════════════════════════════════════════
# 关键词匹配
# ═══════════════════════════════════════════════════════════════

def match_keyword(title: str) -> Tuple[bool, Optional[str]]:
    """
    检查标题是否匹配羽绒行业关键词
    返回: (是否匹配, 匹配的关键词)
    """
    if not title:
        return False, None

    title_lower = title.lower()

    # 过滤词检查
    for filter_word in FILTER_WORDS:
        if filter_word.lower() in title_lower:
            return False, None

    # 关键词匹配
    for keyword in DOWN_KEYWORDS:
        if keyword.startswith("/") and keyword.endswith("/"):
            # 正则匹配
            pattern = keyword[1:-1]
            if re.search(pattern, title, re.IGNORECASE):
                return True, keyword
        else:
            # 普通匹配
            if keyword.lower() in title_lower:
                return True, keyword

    return False, None


def filter_news(news_list: List[Dict]) -> List[Dict]:
    """筛选出羽绒行业相关的新闻"""
    matched = []

    for item in news_list:
        title = item.get("title", "")
        is_match, keyword = match_keyword(title)

        if is_match:
            item["matched_keyword"] = keyword
            matched.append(item)

    print(f"关键词筛选后: {len(matched)} 条相关新闻")
    return matched


# ═══════════════════════════════════════════════════════════════
# AI 处理（可选）
# ═══════════════════════════════════════════════════════════════

def ai_classify_news(title: str, excerpt: str = "") -> Optional[Dict]:
    """
    使用 AI 对新闻进行分类和生成摘要
    返回: {"category": "...", "excerpt": "...", "tags": [...]}
    """
    if not AI_CONFIG["API_KEY"]:
        return None

    try:
        from litellm import completion

        prompt = f"""请分析这条羽绒行业新闻，返回 JSON 格式：
{{"category": "行业动态/市场分析/科技前沿/政策法规", "excerpt": "一句话摘要(50字内)", "tags": ["标签1", "标签2"]}}

新闻标题：{title}
{f'内容摘要：{excerpt}' if excerpt else ''}

只返回 JSON，不要其他内容。"""

        response = completion(
            model=AI_CONFIG["MODEL"],
            messages=[{"role": "user", "content": prompt}],
            api_key=AI_CONFIG["API_KEY"],
            temperature=AI_CONFIG["TEMPERATURE"],
            max_tokens=AI_CONFIG["MAX_TOKENS"],
        )

        content = response.choices[0].message.content.strip()
        # 提取 JSON
        if "```" in content:
            content = re.search(r'```(?:json)?\s*([\s\S]+?)\s*```', content)
            if content:
                content = content.group(1)

        result = json.loads(content)
        return result

    except Exception as e:
        print(f"  AI 分类失败: {e}")
        return None


def process_with_ai(news_list: List[Dict], limit: int = 50) -> List[Dict]:
    """用 AI 处理新闻列表"""
    if not AI_CONFIG["API_KEY"]:
        print("未配置 AI API Key，跳过 AI 处理")
        return news_list

    print(f"AI 处理中（限制 {limit} 条）...")
    processed = []

    for i, item in enumerate(news_list[:limit]):
        title = item.get("title", "")
        ai_result = ai_classify_news(title, item.get("excerpt", ""))

        if ai_result:
            item["category"] = ai_result.get("category", "行业动态")
            item["excerpt"] = ai_result.get("excerpt", title[:50])
            item["tags"] = json.dumps(ai_result.get("tags", []), ensure_ascii=False)
        else:
            item["category"] = "行业动态"
            item["excerpt"] = title[:80]
            item["tags"] = "[]"

        processed.append(item)

        # 进度显示
        if (i + 1) % 10 == 0:
            print(f"  已处理 {i + 1}/{min(len(news_list), limit)} 条")

    # 剩余的保持原样
    if len(news_list) > limit:
        for item in news_list[limit:]:
            item["category"] = "行业动态"
            item["excerpt"] = item.get("title", "")[:80]
            item["tags"] = "[]"
            processed.append(item)

    return processed


# ═══════════════════════════════════════════════════════════════
# 存储到数据库
# ═══════════════════════════════════════════════════════════════

def save_to_db(news_list: List[Dict]) -> int:
    """将新闻存入数据库"""
    saved = 0
    today = datetime.now().strftime("%Y-%m-%d")

    for item in news_list:
        record = {
            "title": item.get("title", ""),
            "excerpt": item.get("excerpt", ""),
            "content": item.get("content"),
            "category": item.get("category", "行业动态"),
            "source": item.get("platform", item.get("source", "")),
            "source_url": item.get("url", ""),
            "tags": item.get("tags", "[]"),
            "published_at": today,
        }

        if insert_news(record):
            saved += 1

    print(f"保存到数据库: {saved} 条")
    return saved


# ═══════════════════════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════════════════════

def collect_news(use_ai: bool = True) -> List[Dict]:
    """
    采集新闻主流程

    Args:
        use_ai: 是否使用 AI 处理

    Returns:
        新闻列表
    """
    print("=" * 50)
    print(f"羽绒行业新闻采集 - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 50)

    # 1. 获取原始数据
    all_news = fetch_all_platforms()
    if not all_news:
        print("未获取到任何数据")
        return []

    # 2. 关键词筛选
    matched_news = filter_news(all_news)
    if not matched_news:
        print("未找到相关新闻")
        return []

    # 3. AI 处理（可选）
    if use_ai and AI_CONFIG["API_KEY"]:
        matched_news = process_with_ai(matched_news, limit=30)
    else:
        # 不使用 AI 时，设置默认值
        for item in matched_news:
            item["category"] = "行业动态"
            item["excerpt"] = item.get("title", "")[:80]
            item["tags"] = "[]"

    # 4. 存入数据库
    save_to_db(matched_news)

    print("=" * 50)
    print(f"采集完成，共 {len(matched_news)} 条新闻")
    print("=" * 50)

    return matched_news


# ═══════════════════════════════════════════════════════════════
# 导出为 JSON（供前端使用）
# ═══════════════════════════════════════════════════════════════

def export_to_json(output_path: str = None, limit: int = 50):
    """从数据库导出新闻为 JSON 文件"""
    if output_path is None:
        output_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data", "news.json"
        )

    news = get_news(limit=limit)

    # 格式化输出
    output = {
        "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(news),
        "items": news
    }

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"导出 {len(news)} 条新闻到 {output_path}")
    return output_path


# ═══════════════════════════════════════════════════════════════
# 命令行入口
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="羽绒行业新闻采集器")
    parser.add_argument("command", choices=["collect", "export"], help="命令")
    parser.add_argument("--no-ai", action="store_true", help="不使用 AI 处理")
    parser.add_argument("--limit", type=int, default=50, help="导出数量限制")

    args = parser.parse_args()

    if args.command == "collect":
        collect_news(use_ai=not args.no_ai)
    elif args.command == "export":
        export_to_json(limit=args.limit)
