"""
行业信息采集 MVP。

目标：
- 增量采集，不清空历史新闻。
- 先用规则评分保证稳定，再用 AI 做摘要/分类/影响判断增强。
- 输出可直接进入“行情事件流”的结构化字段。
"""

import hashlib
from html.parser import HTMLParser
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from typing import Dict, Iterable, List, Optional
from urllib.parse import parse_qs, quote, unquote, urlencode, urljoin, urlparse, urlunparse

import feedparser
import requests

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import get_connection, init_db, insert_knowledge, insert_news


TRENDRADAR_PATH = Path(__file__).resolve().parents[2] / "TrendRadar"

DEFAULT_FEEDS = [
    {"name": "中国羽绒工业协会", "url": "https://www.cndown.org/rss.xml", "authority": 18},
    {"name": "中国纺织报", "url": "https://www.ctn1986.com/rss.xml", "authority": 12},
]

DEFAULT_SEARCH_QUERIES = [
    "羽绒 行业",
    "羽绒 价格 行情",
    "羽绒 进口 出口",
    "羽绒服 供应链",
    "鸭绒 鹅绒",
    "羽绒羽毛 标准",
    "GB/T 17685 羽绒",
    "羽绒 原料 价格",
    "波司登 羽绒",
    "鸭鸭 羽绒",
    "羽绒 质量 检测",
    "羽绒 碳足迹 ESG",
    "无为 羽毛羽绒",
    "吴川 羽绒",
    "萧山 羽绒",
]

DEFAULT_HTML_SOURCES = [
    {"name": "中国羽绒信息网", "url": "https://www.cfd.com.cn/", "authority": 32},
    {"name": "中国羽绒信息网-最新资讯", "url": "https://www.cfd.com.cn/index.php?s=%2FWeb%2FIndex%2Fthenew.html", "authority": 32},
    {"name": "中国羽绒信息网-国内新闻", "url": "https://www.cfd.com.cn/index.php?s=%2FWeb%2FNews%2Fchina.html", "authority": 30},
    {"name": "中国羽绒信息网-国际资讯", "url": "https://www.cfd.com.cn/index.php?s=%2FWeb%2FNews%2Finternational.html", "authority": 28},
    {"name": "中国羽绒信息网-协会动态", "url": "https://www.cfd.com.cn/index.php?s=%2FWeb%2FNews%2Fassociation.html", "authority": 30},
    {"name": "中国羽绒信息网-质量标准", "url": "https://www.cfd.com.cn/index.php?s=%2FWeb%2FStandard%2Fpreface.html", "authority": 32},
    {"name": "中国羽绒信息网-羽绒百科", "url": "https://www.cfd.com.cn/index.php?s=%2FWeb%2FKnowledge%2Fpreface.html", "authority": 26},
    {"name": "南京羊毛市场", "url": "https://www.woolmarket.com.cn/zh/news.php", "authority": 14},
]

DEFAULT_WECHAT_SEARCH_QUERIES = [
    "羽绒 行业",
    "羽绒 2026",
    "羽绒羽毛 2026",
    "羽绒 新国标 2026",
    "羽绒 价格 行情",
    "羽绒 出口 进口",
    "中国羽绒工业协会 羽绒",
    "中羽协 羽绒",
]


class LinkExtractor(HTMLParser):
    """Small stdlib-only HTML link extractor for source index pages."""

    def __init__(self):
        super().__init__()
        self.links = []
        self._current_href = ""
        self._current_text = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return
        attrs_map = dict(attrs)
        self._current_href = attrs_map.get("href", "")
        self._current_text = []

    def handle_data(self, data):
        if self._current_href:
            self._current_text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() != "a" or not self._current_href:
            return
        text = _clean_text(" ".join(self._current_text))
        if text:
            self.links.append((text, self._current_href))
        self._current_href = ""
        self._current_text = []

DIRECT_KEYWORDS = [
    "羽绒", "鸭绒", "鹅绒", "白鸭绒", "灰鸭绒", "白鹅绒", "灰鹅绒",
    "绒子", "含绒量", "蓬松度", "羽毛", "原料绒", "原料毛",
    "羽绒服", "羽绒被", "羽绒枕", "RDS", "GB/T 14272", "GB/T 17685",
    "羽绒价格", "羽绒行情", "羽绒出口", "羽绒标准", "水洗羽绒",
    "羽绒羽毛", "羽毛羽绒", "羽绒产业", "羽协", "羽博会",
]

CORE_DOWN_KEYWORDS = [
    "羽绒", "鸭绒", "鹅绒", "白鸭绒", "灰鸭绒", "白鹅绒", "灰鹅绒",
    "羽绒服", "羽绒被", "羽绒枕", "羽毛羽绒", "羽绒羽毛", "绒子",
    "蓬松度", "含绒量", "水洗羽绒", "原料绒", "原料毛", "IDFB", "RDS",
]

DOWN_FOCUSED_SOURCES = ["羽绒", "唐贸", "down", "cfd", "cndown", "yrjw"]

CONTEXT_KEYWORDS = [
    "纺织", "服装", "家纺", "保暖", "填充", "外贸", "出口", "进口",
    "供应链", "原料", "检测", "认证", "标准", "政策", "海关", "消费",
    "贵港", "平湖", "吴川", "宣城", "杭州", "广交会", "低碳", "团体标准",
]

NEGATIVE_KEYWORDS = [
    "八卦", "明星", "穿搭", "网红", "直播带货", "广告", "招商加盟",
    "显卡", "5090", "GPU", "游戏", "娱乐", "彩票", "足球", "楼市", "股市",
    "情侣", "同款", "必备", "好物", "爆款", "优惠", "购物", "种草",
    "让你温暖过冬", "冬季保暖必备", "选购指南",
    # 本地生活类骚扰内容（招聘 / 租房 / 便民 / 寻物等）
    "招聘", "求职", "兼职", "诚聘", "高薪", "急招", "司机", "保姆", "钟点工",
    "租房", "出租", "转租", "整租", "合租", "公寓出租", "厂房出租", "门面出租",
    "房源", "二手房", "中介", "便民", "便民信息", "送餐", "外卖代送",
    "收购库存", "回收", "废品", "承接加工", "代加工", "搬家", "开锁",
    "寻人", "寻物", "失物", "二手转让", "本地生活", "同城信息",
]

# 命中即直接判低质量信源的关键词（出现在 source 名称里）
SPAM_SOURCE_KEYWORDS = [
    "招聘", "便民", "人力", "求职", "房产", "租房", "中介", "二手",
    "聚一起", "同城", "本地宝", "寻人", "外卖", "跑腿",
]

# 标题里出现 ≥3 个本地生活类服务词，判为服务大杂烩广告
SERVICE_SPAM_TOKENS = [
    "招聘", "求职", "兼职", "出租", "转租", "租房", "房源", "便民",
    "送餐", "外卖", "收购", "回收", "加工", "搬家", "开锁", "寻人", "寻物",
]

CFD_CATEGORY_MAP = {
    "市场行情": "行情价格",
    "标准检测": "政策标准",
    "质量监督": "质量监督",
    "政策法规": "政策标准",
    "协会动态": "协会动态",
    "行业新闻": "行业动态",
    "会员企业": "企业动态",
    "国际资讯": "国际资讯",
    "羽绒知识": "专业知识",
}

PRICE_UP_WORDS = ["涨价", "上涨", "走高", "偏强", "供给偏紧", "供应紧张", "紧缺", "需求增长", "出口增长", "成本上升", "供不应求"]
PRICE_DOWN_WORDS = ["降价", "下跌", "走弱", "偏弱", "需求疲软", "库存高", "供应增加", "供过于求", "过剩"]
MAX_NEWS_AGE_DAYS = int(os.getenv("MAX_NEWS_AGE_DAYS", "180"))
DEFAULT_FRESH_HOURS = int(os.getenv("NEWS_FRESH_HOURS", "48"))


def _clean_text(text: str) -> str:
    """Remove HTML tags and normalize whitespace."""
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = unescape(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _deduplicate_sentences(text: str) -> str:
    """Remove duplicate sentences while preserving order.

    Handles the common issue where source content has repeated sentences.
    Also handles duplicates separated by Chinese semicolons (金绒网 pattern).
    Note:
    - We don't use English period (.) because it would break decimal numbers
      like "14.2%" into "14." and "2%".
    """
    if not text:
        return ""

    # Normalize whitespace first
    text = re.sub(r"\s+", " ", text).strip()

    # Step 1: Deduplicate clauses separated by Chinese semicolon + space
    # This handles the 金绒网 pattern: "clause； clause；" and suffix duplicates
    if "； " in text:
        parts = text.split("；")
        seen_parts = set()
        unique_parts = []
        for part in parts:
            part = part.strip()
            if not part:
                continue

            # Check for exact duplicate
            if part in seen_parts:
                continue

            # Check if this part is a suffix of a previous part (copy-paste error)
            is_suffix = False
            for prev in unique_parts:
                if prev.endswith(part) and len(part) < len(prev):
                    is_suffix = True
                    break

            if not is_suffix:
                seen_parts.add(part)
                unique_parts.append(part)

        text = "；".join(unique_parts)
        if not text.endswith("；") and not text.endswith("。"):
            text += "；"

    # Step 2: Split by Chinese sentence endings for sentence-level dedup
    sentences = re.split(r'(?<=[。！？])\s*', text)

    seen = set()
    unique = []
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if sent not in seen:
            seen.add(sent)
            unique.append(sent)

    return "".join(unique)


def _clean_content(text: str, max_len: int = 2000) -> str:
    """Clean content for storage: remove duplicates, fix entities, normalize.

    Args:
        text: Raw content text
        max_len: Maximum length to store (default 2000 chars)

    Returns:
        Cleaned content ready for storage
    """
    if not text:
        return ""

    # Clean HTML entities and tags
    text = _clean_text(text)

    # Remove duplicate sentences
    text = _deduplicate_sentences(text)

    # Truncate if needed
    if len(text) > max_len:
        text = text[:max_len]
        # Try to end at a sentence boundary
        last_period = max(text.rfind("。"), text.rfind("！"), text.rfind("？"), text.rfind("."))
        if last_period > max_len * 0.8:
            text = text[:last_period + 1]

    return text


def _parse_date(value: str, default_today: bool = False) -> str:
    if not value:
        return datetime.now().strftime("%Y-%m-%d") if default_today else ""
    try:
        parsed = parsedate_to_datetime(value).replace(tzinfo=None)
        if parsed.date() <= (datetime.now() + timedelta(days=1)).date():
            return parsed.strftime("%Y-%m-%d")
        return datetime.now().strftime("%Y-%m-%d") if default_today else ""
    except Exception:
        pass
    match = re.search(r"\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2}", value)
    if not match:
        return datetime.now().strftime("%Y-%m-%d") if default_today else ""
    numbers = re.findall(r"\d+", match.group(0))
    if len(numbers) >= 3:
        try:
            parsed = datetime(int(numbers[0]), int(numbers[1]), int(numbers[2]))
            if parsed.date() <= (datetime.now() + timedelta(days=1)).date():
                return parsed.strftime("%Y-%m-%d")
        except ValueError:
            return datetime.now().strftime("%Y-%m-%d") if default_today else ""
    return datetime.now().strftime("%Y-%m-%d") if default_today else ""


def _is_recent_enough(published_at: str, max_age_days: int = MAX_NEWS_AGE_DAYS) -> bool:
    if not published_at:
        return False
    try:
        published = datetime.strptime(published_at[:10], "%Y-%m-%d")
    except ValueError:
        return False
    age_days = (datetime.now() - published).days
    return 0 <= age_days <= max_age_days


def age_days_for_hours(hours: int) -> int:
    """日期粒度内容的小时窗口换算。

    新闻源多数只给 YYYY-MM-DD，没有具体时分秒。48 小时窗口需要保留一个
    日期粒度容错日，否则当天上午运行时会误杀前天中午之后仍在 48 小时内的内容。
    这个容错只影响近几天，不会让一年前旧文进入实时信息流。
    """
    if hours <= 24:
        return 0
    return max(1, int((hours + 23) / 24))


def _extract_date_near_link(html: str, title: str) -> str:
    """Best-effort date extraction from text near an index-page link."""
    if not title:
        return datetime.now().strftime("%Y-%m-%d")
    idx = html.find(title)
    if idx < 0:
        return datetime.now().strftime("%Y-%m-%d")
    before = html[max(0, idx - 180): idx]
    after = html[idx + len(title): idx + len(title) + 220]
    window = _clean_text(f"{before} {after}")
    match = re.search(r"\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2}", window)
    if match:
        return _parse_date(match.group(0))
    short_match = re.search(r"(?<!\d)(\d{1,2})[-/.月](\d{1,2})(?!\d)", window)
    if short_match:
        year = datetime.now().year
        month = int(short_match.group(1))
        day = int(short_match.group(2))
        return _parse_date(f"{year:04d}-{month:02d}-{day:02d}")
    return ""


def _extract_article_detail(html: str) -> Dict:
    article_html = html
    article_match = re.search(
        r'<div[^>]+class=["\'][^"\']*(?:newsDetail|header_info)[^"\']*["\'][\s\S]{0,2500}',
        html,
        re.IGNORECASE,
    )
    if article_match:
        article_html = article_match.group(0)
    text = _clean_text(article_html)
    date_patterns = [
        r"(?:发布时间|发布日期|发表时间|时间|日期|更新日期|来源：[^ ]{0,20})[:：\s]*(\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2})",
        r"(\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2})",
    ]
    published_at = ""
    for pattern in date_patterns:
        match = re.search(pattern, text)
        if match:
            published_at = _parse_date(match.group(1))
            if published_at:
                break

    summary = ""
    meta_match = re.search(
        r'<meta[^>]+(?:name|property)=["\'](?:description|og:description)["\'][^>]+content=["\']([^"\']+)["\']',
        html,
        re.IGNORECASE,
    )
    if meta_match:
        summary = _clean_text(meta_match.group(1))

    return {
        "published_at": published_at,
        "summary": summary[:180],
    }


TRACKING_QUERY_KEYS = {
    "adchannelid",
    "channel",
    "ch",
    "from",
    "from_source",
    "fr",
    "frmc",
    "hmsr",
    "spm",
    "src",
    "token",
    "utm_campaign",
    "utm_content",
    "utm_medium",
    "utm_source",
    "utm_term",
}


def canonicalize_url(url: str) -> str:
    """Normalize article URLs so tracking parameters do not defeat dedupe."""
    url = (url or "").strip()
    if not url:
        return ""
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return url

    kept_params = []
    query = parse_qs(parsed.query, keep_blank_values=True)
    for key, values in query.items():
        lower_key = key.lower()
        if lower_key in TRACKING_QUERY_KEYS or lower_key.startswith("utm_"):
            continue
        for value in values:
            kept_params.append((key, value))

    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"
    if netloc.endswith("weixin.sogou.com") and path == "/link":
        encrypted_url = query.get("url", [""])[0]
        kept_params = [("url", encrypted_url)] if encrypted_url else []
    if netloc.endswith("news.qq.com") and path.startswith("/rain/"):
        kept_params = []

    return urlunparse((
        parsed.scheme.lower(),
        netloc,
        path,
        "",
        urlencode(kept_params, doseq=True),
        "",
    ))


def _content_hash(title: str, url: str) -> str:
    raw = f"{title}|{canonicalize_url(url)}".strip().lower()
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _normalized_title_key(title: str) -> str:
    title = unquote(_clean_text(title)).lower()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", title)


def _dedupe_key(title: str, url: str, source: str = "", published_at: str = "") -> str:
    canonical_url = canonicalize_url(url)
    parsed = urlparse(canonical_url)
    title_key = _normalized_title_key(title)
    source_key = _clean_text(source).lower()
    date_key = (published_at or "")[:10]
    is_wechat_source = source_key.startswith("微信公众号-".lower())
    is_wechat_url = (
        parsed.netloc.endswith("weixin.sogou.com")
        or parsed.netloc.endswith("mp.weixin.qq.com")
    )
    if (is_wechat_source or is_wechat_url) and title_key:
        return f"title:{title_key}|source:{source_key}|date:{date_key}"
    if canonical_url:
        return f"url:{canonical_url}"
    return f"title:{title_key}|source:{source_key}|date:{date_key}"


def _content_hash_for_item(title: str, url: str, source: str = "", published_at: str = "") -> str:
    raw = _dedupe_key(title, url, source, published_at).strip().lower()
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _recency_score(published_at: str) -> int:
    try:
        published = datetime.strptime(published_at[:10], "%Y-%m-%d")
    except ValueError:
        return 0
    age_days = max(0, (datetime.now() - published).days)
    if age_days <= 1:
        return 15
    if age_days <= 3:
        return 10
    if age_days <= 7:
        return 6
    return 2


def score_article(item: Dict) -> Dict:
    text = f"{item.get('title', '')} {item.get('summary', '')} {item.get('source', '')}"
    title = item.get("title", "")
    title_summary = f"{title} {item.get('summary', '')}"
    source_name = item.get("source", "")
    direct_hits = [kw for kw in DIRECT_KEYWORDS if kw.lower() in text.lower()]
    core_hits = [kw for kw in CORE_DOWN_KEYWORDS if kw.lower() in title_summary.lower()]
    context_hits = [kw for kw in CONTEXT_KEYWORDS if kw.lower() in text.lower()]
    negative_hits = [kw for kw in NEGATIVE_KEYWORDS if kw in text]
    source_is_down_focused = any(word.lower() in source_name.lower() for word in DOWN_FOCUSED_SOURCES)
    source_is_spam = any(word in source_name for word in SPAM_SOURCE_KEYWORDS)
    service_spam_count = sum(1 for tok in SERVICE_SPAM_TOKENS if tok in title)

    # 硬否决 1：本地生活/招聘/房产类信源直接淘汰，不论标题是否塞了"羽绒"诱饵
    if source_is_spam:
        return {
            "relevance_score": 0,
            "quality_score": 0,
            "matched_keywords": [],
            "negative_keywords": negative_hits,
            "reject_reason": "spam_source",
        }

    # 硬否决 2：标题中本地生活服务关键词 ≥2 个，判定为服务大杂烩广告
    if service_spam_count >= 2:
        return {
            "relevance_score": 0,
            "quality_score": 0,
            "matched_keywords": [],
            "negative_keywords": negative_hits,
            "reject_reason": "service_spam_title",
        }

    # 硬否决 3：与原本相同 — 通用纺织类无核心羽绒词
    if not core_hits and not source_is_down_focused:
        return {
            "relevance_score": 0,
            "quality_score": 0,
            "matched_keywords": [],
            "negative_keywords": negative_hits,
            "reject_reason": "generic_textile_without_down_keyword",
        }

    direct_score = min(55, len(direct_hits) * 15)
    context_score = min(18, len(context_hits) * 6)
    authority_score = int(item.get("authority", 0))

    # 微信公众号来源给予默认高权威度
    if not authority_score and "微信公众号" in source_name:
        authority_score = 80

    if not core_hits:
        authority_score = min(authority_score, 24)
    recency = _recency_score(item.get("published_at", ""))
    penalty = len(negative_hits) * 18

    relevance = max(0, min(100, direct_score + context_score + authority_score + recency - penalty))
    quality = max(0, min(100, relevance * 0.7 + authority_score + recency))

    return {
        "relevance_score": round(relevance, 1),
        "quality_score": round(quality, 1),
        "matched_keywords": list(dict.fromkeys(core_hits + direct_hits + context_hits)),
        "negative_keywords": negative_hits,
    }


def classify_event(item: Dict, score: Dict) -> Dict:
    text = f"{item.get('title', '')} {item.get('summary', '')}"
    title_text = item.get('title', '').rstrip()

    if any(word in text for word in PRICE_UP_WORDS):
        direction = "利多"
    elif any(word in text for word in PRICE_DOWN_WORDS):
        direction = "利空"
    else:
        direction = "中性"

    targets = []
    for keyword, target in [
        ("鸭绒", "鸭绒"), ("鹅绒", "鹅绒"), ("白鸭绒", "白鸭绒"),
        ("灰鸭绒", "灰鸭绒"), ("白鹅绒", "白鹅绒"), ("灰鹅绒", "灰鹅绒"),
        ("原料绒", "原料绒"), ("原料毛", "原料毛"), ("羽绒服", "成品绒"),
    ]:
        if keyword in text and target not in targets:
            targets.append(target)
    if not targets and "羽绒" in text:
        targets.append("羽绒行业")

    if any(kw in text for kw in ["标准", "政策", "海关", "认证", "RDS", "GB/T"]):
        event_type = "政策标准"
    elif any(kw in text for kw in ["价格", "行情", "涨", "跌", "采购"]):
        event_type = "行情价格"
    elif any(kw in text for kw in ["出口", "进口", "订单", "需求", "消费"]):
        event_type = "供需贸易"
    elif any(kw in text for kw in [
        # 检测技术类
        "检测", "工艺", "技术", "蓬松度",
        # 基础知识类（适配"曹宗华的羽绒生活"等科普公众号）
        "如何", "什么是", "怎样", "为什么", "科普", "百科",
        "选购", "选择", "保养", "清洗", "洗涤", "护理",
        "区别", "对比", "比较", "指南", "攻略", "技巧",
        # 专业问答类
        "企业常问", "常见问题", "问答", "交流", "问题",
    ]) or title_text.endswith('?') or title_text.endswith('？'):
        event_type = "专业知识"
    else:
        event_type = "行业动态"

    relevance = score["relevance_score"]
    intensity = "强" if relevance >= 78 else "中" if relevance >= 58 else "弱"

    return {
        "category": event_type if event_type != "供需贸易" else "市场分析",
        "event_type": event_type,
        "impact_direction": direction,
        "impact_intensity": intensity,
        "impact_targets": targets,
    }


def _summarize(item: Dict) -> Dict:
    title = item.get("title", "")
    summary = _clean_text(item.get("summary", ""))
    if summary:
        return {"excerpt": summary[:120], "tags": []}
    return {"excerpt": title[:80], "tags": []}


def _enhance_with_ai(item: Dict, event: Dict) -> Dict:
    try:
        from ai_service import call_ai_json, is_configured
    except Exception:
        return {}

    if not is_configured():
        return {}

    prompt = f"""请把以下羽绒行业信息结构化，返回 JSON：
{{"excerpt":"60字内摘要","category":"行业动态/市场分析/科技前沿/政策法规/专业知识","tags":["标签1","标签2"],"impactDirection":"利多/利空/中性","impactIntensity":"强/中/弱","impactTargets":["鸭绒/鹅绒/原料绒/羽绒行业"],"eventType":"行情价格/政策标准/供需贸易/专业知识/行业动态"}}

标题：{item.get('title', '')}
摘要：{item.get('summary', '')}
来源：{item.get('source', '')}

只返回 JSON。"""
    result = call_ai_json(prompt, temperature=0.2, max_tokens=500)
    if not result:
        return {}
    return {
        "excerpt": result.get("excerpt"),
        "category": result.get("category") or event["category"],
        "tags": result.get("tags") or [],
        "impact_direction": result.get("impactDirection") or event["impact_direction"],
        "impact_intensity": result.get("impactIntensity") or event["impact_intensity"],
        "impact_targets": result.get("impactTargets") or event["impact_targets"],
        "event_type": result.get("eventType") or event["event_type"],
    }


def read_trendradar_items(date: Optional[str] = None) -> List[Dict]:
    date = date or datetime.now().strftime("%Y-%m-%d")
    items = []
    specs = [
        ("news", "news_items", "platform_id", "rank"),
        ("rss", "rss_items", "feed_id", "published_at"),
    ]

    for folder, table, source_col, order_col in specs:
        db_path = TRENDRADAR_PATH / "output" / folder / f"{date}.db"
        if not db_path.exists():
            continue
        try:
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(f"SELECT * FROM {table} ORDER BY {order_col}")
            for row in cursor.fetchall():
                title = row["title"] if "title" in row.keys() else ""
                url = row["url"] if "url" in row.keys() else ""
                source = row[source_col] if source_col in row.keys() else folder
                summary = row["summary"] if "summary" in row.keys() else ""
                published_at = row["published_at"] if "published_at" in row.keys() else date
                items.append({
                    "title": title,
                    "url": url,
                    "source": source,
                    "summary": summary,
                    "published_at": _parse_date(published_at, default_today=False),
                    "authority": 6,
                    "channel": f"trendradar_{folder}",
                })
            conn.close()
        except Exception as e:
            print(f"[信息采集] TrendRadar 读取失败 {db_path}: {e}")

    return items


def read_feed_items(feed_sources: Iterable[Dict]) -> List[Dict]:
    items = []
    session = requests.Session()
    session.headers.update({
        "User-Agent": "DownInfoAssistant/1.0 (+industry information aggregator)",
    })

    for source in feed_sources:
        try:
            response = session.get(source["url"], timeout=12)
            if response.status_code >= 400:
                continue
            feed = feedparser.parse(response.content)
            for entry in feed.entries[:30]:
                link = canonicalize_url(_normalize_feed_link(entry.get("link", "")))
                entry_source = entry.get("news_source") or source.get("name", feed.feed.get("title", "RSS"))
                raw_summary = entry.get("summary", "")
                items.append({
                    "title": _clean_text(entry.get("title", "")),
                    "url": link,
                    "source": entry_source,
                    "summary": _clean_content(raw_summary, max_len=500),
                    "content": _clean_content(raw_summary, max_len=2000),
                    "published_at": _parse_date(entry.get("published", "") or entry.get("updated", ""), default_today=False),
                    "authority": source.get("authority", 8),
                    "channel": "rss",
                })
        except Exception as e:
            print(f"[信息采集] RSS 读取失败 {source.get('url')}: {e}")

    return items


def _normalize_feed_link(link: str) -> str:
    """把新闻搜索 RSS 的跳转链接还原成原始文章链接，便于去重和打开原文。"""
    if not link:
        return ""
    parsed = urlparse(link)
    query = parse_qs(parsed.query)
    if "url" in query and query["url"]:
        return unquote(query["url"][0])
    return link


def _bing_news_feed(query: str, authority: int = 18) -> Dict:
    return {
        "name": f"Bing新闻-{query}",
        "url": f"https://www.bing.com/news/search?q={quote(query)}&format=rss&setlang=zh-CN",
        "authority": authority,
    }


def get_search_queries() -> List[str]:
    now = datetime.now()
    dynamic = [
        f"羽绒 {now.year}",
        f"羽绒 {now.month}月",
        f"羽绒 {now.month}月{now.day}日",
        f"羽绒 行情 {now.month}月",
        f"羽绒 标准 {now.year}",
        f"羽绒 出口 {now.year}",
        f"羽绒服 市场 {now.year}",
    ]
    raw = os.getenv("NEWS_SEARCH_QUERIES", "")
    configured = [item.strip() for item in raw.split(",") if item.strip()] if raw else []
    queries = configured + dynamic + DEFAULT_SEARCH_QUERIES
    deduped = []
    seen = set()
    for query in queries:
        if query in seen:
            continue
        seen.add(query)
        deduped.append(query)
    return deduped


def _extract_sogou_blocks(html: str) -> List[str]:
    return re.findall(
        r'<li[^>]*id=["\']sogou_vr_11002601_box_\d+["\'][\s\S]*?</li>',
        html,
        flags=re.IGNORECASE,
    )


def _extract_sogou_field(block: str, pattern: str) -> str:
    match = re.search(pattern, block, flags=re.IGNORECASE)
    if not match:
        return ""
    return _clean_text(match.group(1))


def _resolve_sogou_wechat_link(session: requests.Session, base_url: str, href: str) -> str:
    href = unescape(href or "").replace("&amp;", "&")
    if not href:
        return ""
    url = urljoin(base_url, href)
    parsed = urlparse(url)
    if parsed.netloc.endswith("weixin.sogou.com") and parsed.path == "/link":
        return url
    try:
        response = session.get(url, timeout=8, allow_redirects=False)
        parts = re.findall(r"url\s*\+=\s*'([^']*)'", response.text)
        if parts:
            return "".join(parts).replace("@", "")
    except Exception:
        return url
    return url


def get_wechat_search_queries() -> List[str]:
    now = datetime.now()
    dynamic = [
        f"羽绒 {now.year}",
        f"羽绒羽毛 {now.year}",
        f"羽绒 价格 {now.year}",
        f"羽绒 {now.month}月",
        f"羽绒 {now.month}月{now.day}日",
        f"羽绒 行情 {now.month}月",
        f"羽绒 新国标 {now.year}",
        f"羽绒 协会 {now.year}",
    ]
    raw = os.getenv("NEWS_WECHAT_QUERIES", "")
    configured = [item.strip() for item in raw.split(",") if item.strip()] if raw else []
    queries = configured + dynamic + DEFAULT_WECHAT_SEARCH_QUERIES
    deduped = []
    seen = set()
    for query in queries:
        if query in seen:
            continue
        seen.add(query)
        deduped.append(query)
    return deduped


def _fetch_sogou_search_html(session: requests.Session, url: str) -> str:
    try:
        response = session.get(url, timeout=12)
        response.encoding = response.apparent_encoding or response.encoding
        if response.status_code < 400 and "antispider" not in response.url and _extract_sogou_blocks(response.text):
            return response.text
    except Exception:
        pass

    try:
        result = subprocess.run(
            ["curl", "-L", "-s", "--max-time", "12", url],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode == 0 and _extract_sogou_blocks(result.stdout):
            return result.stdout
    except Exception:
        pass
    return ""


def read_wechat_search_items(queries: Optional[Iterable[str]] = None, max_per_query: int = 8) -> List[Dict]:
    """Read public WeChat article search results from Sogou Weixin.

    This is a discovery/abstract channel: it provides timely account/title/snippet metadata
    and stores the original mp.weixin URL when Sogou exposes it without requiring article-page login.
    Full-text ingestion still uses the WeChat URL queue.
    """
    items = []
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })
    base_url = "https://weixin.sogou.com"

    for query in queries or get_wechat_search_queries():
        try:
            search_url = f"{base_url}/weixin?type=2&query={quote(query)}"
            html = _fetch_sogou_search_html(session, search_url)
            if not html:
                continue
            added = 0
            for block in _extract_sogou_blocks(html):
                if added >= max_per_query:
                    break
                title = _extract_sogou_field(
                    block,
                    r'id=["\']sogou_vr_11002601_title_\d+["\'][^>]*>([\s\S]*?)</a>',
                )
                summary = _extract_sogou_field(
                    block,
                    r'class=["\']txt-info["\'][^>]*>([\s\S]*?)</p>',
                )
                account = _extract_sogou_field(
                    block,
                    r'<span[^>]+class=["\']all-time-y2["\'][^>]*>([\s\S]*?)</span>',
                )
                href_match = re.search(
                    r'<a(?=[^>]*id=["\']sogou_vr_11002601_title_\d+["\'])[^>]*href=["\']([^"\']+)["\']',
                    block,
                    flags=re.IGNORECASE,
                )
                timestamp_match = re.search(r"timeConvert\(['\"]?(\d+)['\"]?\)", block)
                published_at = _parse_date(
                    datetime.fromtimestamp(int(timestamp_match.group(1))).strftime("%Y-%m-%d")
                    if timestamp_match
                    else "",
                    default_today=False,
                )
                if not title or not published_at:
                    continue

                source_url = canonicalize_url(_resolve_sogou_wechat_link(
                    session,
                    base_url,
                    href_match.group(1) if href_match else search_url,
                ))
                items.append({
                    "title": title,
                    "url": source_url,
                    "source": f"微信公众号-{account or '微信公开文章'}",
                    "summary": summary,
                    "published_at": published_at,
                    "authority": 18,
                    "channel": "wechat_search",
                    "date_verified": True,
                })
                added += 1
        except Exception as e:
            print(f"[信息采集] 微信公开搜索读取失败 {query}: {e}")

    return items


def read_wechat_exporter_items(
    account_names: Optional[Iterable[str]] = None,
    max_per_account: int = 15,
    max_age_days: int = MAX_NEWS_AGE_DAYS,
    download_content: bool = True,
) -> List[Dict]:
    """通过 wechat-article-exporter 获取公众号文章（自动化采集）。

    Args:
        account_names: 要采集的公众号名称列表，为空则从 news_sources 表获取
        max_per_account: 每个公众号最多获取文章数
        max_age_days: 最大文章天数
        download_content: 是否下载全文内容

    Returns:
        文章列表
    """
    try:
        from wechat_exporter_client import (
            WechatArticleExporterClient,
            WechatExporterUnavailable,
            get_exporter_config,
            parse_exporter_article_date,
        )
    except ImportError:
        print("[信息采集] wechat_exporter_client 未安装")
        return []

    config = get_exporter_config()
    if not config:
        print("[信息采集] 未配置 WECHAT_EXPORTER_AUTH_KEY，跳过公众号采集")
        return []

    try:
        client = WechatArticleExporterClient(config)
    except WechatExporterUnavailable as e:
        print(f"[信息采集] wechat-article-exporter 不可用: {e}")
        return []

    items = []

    # 获取要采集的公众号列表
    if account_names is None:
        from source_discovery import get_active_collect_sources, init_source_table
        init_source_table()
        sources = get_active_collect_sources(source_type="wechat", collect_method="wechat_exporter")
        account_names = [s["name"] for s in sources]

    for account_name in account_names or []:
        try:
            # 查找公众号
            account = client.find_best_account(account_name)
            if not account:
                print(f"[信息采集] 未找到公众号: {account_name}")
                continue

            fakeid = account.get("fakeid")
            nickname = account.get("nickname", account_name)

            # 获取文章列表
            articles = client.list_articles(fakeid, begin=0, size=max_per_account)

            for article in articles:
                title = _clean_text(article.get("title", ""))
                url = article.get("link") or article.get("url", "")  # link 是微信文章URL
                if not title or not url:
                    continue

                published_at = parse_exporter_article_date(article)
                if not _is_recent_enough(published_at, max_age_days=max_age_days):
                    continue

                raw_digest = article.get("digest", "")
                summary = _clean_content(raw_digest, max_len=500)

                # 可选：下载全文
                content = ""
                if download_content and os.getenv("WECHAT_EXPORTER_DOWNLOAD_CONTENT", "1") == "1":
                    try:
                        raw_content = client.download_text(url)
                        content = _clean_content(raw_content, max_len=2000)
                        if not summary and content:
                            summary = _clean_content(raw_content[:300], max_len=300)
                    except Exception:
                        pass
                else:
                    content = _clean_content(raw_digest, max_len=2000)

                items.append({
                    "title": title,
                    "url": canonicalize_url(url),
                    "source": f"微信公众号-{nickname}",
                    "summary": summary,
                    "content": content,
                    "published_at": published_at,
                    "authority": 85,  # 公众号默认权威度
                    "channel": "wechat_exporter",
                    "date_verified": True,
                })

            print(f"[信息采集] 公众号 {nickname}: 获取 {len(articles)} 篇文章")

        except Exception as e:
            print(f"[信息采集] 公众号 {account_name} 采集失败: {e}")

    return items


def read_html_source_items(
    html_sources: Iterable[Dict],
    max_per_source: int = 40,
    max_age_days: int = MAX_NEWS_AGE_DAYS,
) -> List[Dict]:
    """Read article links from curated industry index pages."""
    items = []
    session = requests.Session()
    session.headers.update({
        "User-Agent": "DownInfoAssistant/1.0 (+industry information aggregator)",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })

    for source in html_sources:
        try:
            response = session.get(source["url"], timeout=15)
            if response.status_code >= 400:
                continue
            response.encoding = response.apparent_encoding or response.encoding
            html = response.text
            extractor = LinkExtractor()
            extractor.feed(html)

            source_host = urlparse(source["url"]).netloc
            added = 0
            for title, href in extractor.links:
                if added >= max_per_source:
                    break
                title = _clean_text(title)
                if len(title) < 8 or len(title) > 90:
                    continue
                if title in ["首页", "上一页", "下一页", "末页", "更多", "查看更多", "联系我们"]:
                    continue
                absolute_url = canonicalize_url(urljoin(source["url"], href))
                parsed = urlparse(absolute_url)
                if parsed.scheme not in ["http", "https"]:
                    continue
                if parsed.netloc and source_host and parsed.netloc != source_host:
                    continue

                published_at = _extract_date_near_link(html, title)
                summary = ""
                try:
                    detail = session.get(absolute_url, timeout=12)
                    if detail.status_code < 400:
                        detail.encoding = detail.apparent_encoding or detail.encoding
                        detail_info = _extract_article_detail(detail.text)
                        published_at = detail_info.get("published_at") or published_at
                        summary = detail_info.get("summary", "")
                except Exception as e:
                    print(f"[信息采集] 原文核验失败 {absolute_url}: {e}")

                if not _is_recent_enough(published_at, max_age_days=max_age_days):
                    continue

                items.append({
                    "title": title,
                    "url": absolute_url,
                    "source": source.get("name", source_host),
                    "summary": summary,
                    "published_at": published_at,
                    "authority": source.get("authority", 10),
                    "channel": "html",
                    "date_verified": True,
                })
                added += 1
        except Exception as e:
            print(f"[信息采集] HTML 读取失败 {source.get('url')}: {e}")

    return items


def get_configured_feeds() -> List[Dict]:
    feeds = list(DEFAULT_FEEDS)
    feeds.extend(_bing_news_feed(query) for query in get_search_queries())
    try:
        from source_discovery import get_active_collect_sources, init_source_table
        init_source_table()
        for source in get_active_collect_sources(collect_method="rss"):
            feeds.append({
                "name": source.get("name"),
                "url": source.get("url"),
                "authority": source.get("authority") or source.get("quality_score") or 8,
            })
    except Exception as e:
        print(f"[信息采集] 读取数据库 RSS 源失败: {e}")

    raw = os.getenv("NEWS_RSS_FEEDS", "")
    if raw:
        try:
            custom = json.loads(raw)
            if isinstance(custom, list):
                feeds.extend(custom)
        except json.JSONDecodeError:
            for url in raw.split(","):
                url = url.strip()
                if url:
                    feeds.append({"name": url, "url": url, "authority": 8})

    deduped = []
    seen = set()
    for feed in feeds:
        url = feed.get("url", "")
        if not url or url in seen:
            continue
        seen.add(url)
        deduped.append(feed)
    return deduped


def get_configured_html_sources() -> List[Dict]:
    sources = list(DEFAULT_HTML_SOURCES)
    try:
        from source_discovery import get_active_collect_sources, init_source_table
        init_source_table()
        for source in get_active_collect_sources(source_type="web", collect_method="html"):
            sources.append({
                "name": source.get("name"),
                "url": source.get("url"),
                "authority": source.get("authority") or source.get("quality_score") or 8,
            })
    except Exception as e:
        print(f"[信息采集] 读取数据库 HTML 源失败: {e}")

    raw = os.getenv("NEWS_HTML_SOURCES", "")
    if raw:
        try:
            custom = json.loads(raw)
            if isinstance(custom, list):
                sources.extend(custom)
        except json.JSONDecodeError:
            for url in raw.split(","):
                url = url.strip()
                if url:
                    sources.append({"name": urlparse(url).netloc or url, "url": url, "authority": 8})
    deduped = []
    seen = set()
    for source in sources:
        url = source.get("url", "")
        if not url or url in seen:
            continue
        seen.add(url)
        deduped.append(source)
    return deduped


def get_existing_hashes() -> set:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT content_hash FROM news WHERE content_hash IS NOT NULL")
        return {row["content_hash"] for row in cursor.fetchall()}


def dedupe_existing_news() -> Dict[str, int]:
    """Remove historical duplicates after URL canonicalization rules change."""
    init_db()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, title, source, source_url, published_at, quality_score, relevance_score
            FROM news
            ORDER BY CASE
                        WHEN source_url LIKE 'https://mp.weixin.qq.com/%'
                          OR source_url LIKE 'http://mp.weixin.qq.com/%'
                        THEN 1 ELSE 0
                     END DESC,
                     COALESCE(quality_score, 0) DESC,
                     COALESCE(relevance_score, 0) DESC,
                     id ASC
        """)
        rows = [dict(row) for row in cursor.fetchall()]

        keepers = {}
        duplicate_ids = []
        canonical_updates = []
        hash_updates = []

        for row in rows:
            canonical_url = canonicalize_url(row.get("source_url", ""))
            key = _dedupe_key(
                row.get("title", ""),
                canonical_url,
                row.get("source", ""),
                row.get("published_at", ""),
            )

            if key in keepers:
                duplicate_ids.append(row["id"])
                continue

            keepers[key] = row["id"]
            if canonical_url and canonical_url != (row.get("source_url") or ""):
                canonical_updates.append((canonical_url, row["id"]))
            hash_updates.append((_content_hash_for_item(
                row.get("title", ""),
                canonical_url,
                row.get("source", ""),
                row.get("published_at", ""),
            ), row["id"]))

        if duplicate_ids:
            placeholders = ",".join("?" for _ in duplicate_ids)
            cursor.execute(f"DELETE FROM news WHERE id IN ({placeholders})", duplicate_ids)

        for source_url, row_id in canonical_updates:
            cursor.execute("UPDATE news SET source_url = ? WHERE id = ?", (source_url, row_id))

        for content_hash, row_id in hash_updates:
            cursor.execute("UPDATE news SET content_hash = ? WHERE id = ?", (content_hash, row_id))

        conn.commit()
        return {
            "checked": len(rows),
            "deleted": len(duplicate_ids),
            "canonicalized": len(canonical_updates),
        }


def rescore_existing_news(
    hours: int = DEFAULT_FRESH_HOURS,
    min_relevance: float = None,
    min_quality: float = None,
) -> Dict[str, int]:
    """Re-apply the current scoring rules to recent stored news and prune weak items."""
    min_relevance = min_relevance if min_relevance is not None else float(os.getenv("NEWS_FRESH_MIN_RELEVANCE", "55"))
    min_quality = min_quality if min_quality is not None else float(os.getenv("NEWS_FRESH_MIN_QUALITY", "60"))
    cutoff = (datetime.now() - timedelta(days=age_days_for_hours(hours))).strftime("%Y-%m-%d")

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT *
            FROM news
            WHERE date(published_at) >= date(?)
        """, (cutoff,))
        rows = [dict(row) for row in cursor.fetchall()]

        updated = 0
        deleted = 0
        for row in rows:
            item = {
                "title": row.get("title", ""),
                "summary": row.get("excerpt") or row.get("content") or "",
                "source": row.get("source", ""),
                "published_at": row.get("published_at", ""),
                "authority": 18,
            }
            score = score_article(item)
            if score["relevance_score"] < min_relevance or score["quality_score"] < min_quality:
                cursor.execute("DELETE FROM news WHERE id = ?", (row["id"],))
                deleted += 1
                continue

            event = classify_event(item, score)
            cursor.execute("""
                UPDATE news
                SET relevance_score = ?, quality_score = ?, category = ?, tags = ?,
                    impact_direction = ?, impact_intensity = ?, impact_targets = ?,
                    event_type = ?, score_detail = ?, content_hash = ?
                WHERE id = ?
            """, (
                score["relevance_score"],
                score["quality_score"],
                event["category"],
                json.dumps(score["matched_keywords"][:4], ensure_ascii=False),
                event["impact_direction"],
                event["impact_intensity"],
                json.dumps(event["impact_targets"], ensure_ascii=False),
                event["event_type"],
                json.dumps(score, ensure_ascii=False),
                _content_hash_for_item(
                    row.get("title", ""),
                    row.get("source_url", ""),
                    row.get("source", ""),
                    row.get("published_at", ""),
                ),
                row["id"],
            ))
            updated += 1

        conn.commit()
        return {"checked": len(rows), "updated": updated, "deleted": deleted}


def collect_information(
    use_trendradar: bool = True,
    use_feeds: bool = True,
    use_html: bool = True,
    use_wechat_search: bool = True,
    use_wechat_exporter: bool = True,
    use_ai: bool = True,
    ai_limit: int = 12,
    limit: int = 30,
    min_relevance: float = 45,
    min_quality: float = 0,
    max_age_days: int = MAX_NEWS_AGE_DAYS,
) -> List[Dict]:
    init_db()

    raw_items = []
    if use_trendradar:
        raw_items.extend(read_trendradar_items())
    if use_feeds:
        raw_items.extend(read_feed_items(get_configured_feeds()))
    if use_html:
        raw_items.extend(read_html_source_items(get_configured_html_sources(), max_age_days=max_age_days))
    if use_wechat_search:
        raw_items.extend(read_wechat_search_items())
    if use_wechat_exporter:
        raw_items.extend(read_wechat_exporter_items(max_age_days=max_age_days))

    existing_hashes = get_existing_hashes()
    candidates = []
    seen = set()
    source_stats = {}

    for item in raw_items:
        title = _clean_text(item.get("title", ""))
        if not title:
            continue
        source_name = item.get("source", "") or "unknown"
        stats = source_stats.setdefault(source_name, {"raw": 0, "fresh": 0, "candidates": 0, "saved": 0})
        stats["raw"] += 1
        item["title"] = title
        item["summary"] = _clean_text(item.get("summary", ""))
        item["url"] = canonicalize_url(item.get("url", ""))
        if not _is_recent_enough(item.get("published_at", ""), max_age_days=max_age_days):
            continue
        stats["fresh"] += 1
        item_hash = _content_hash_for_item(
            title,
            item.get("url", ""),
            item.get("source", ""),
            item.get("published_at", ""),
        )
        if item_hash in existing_hashes or item_hash in seen:
            continue
        seen.add(item_hash)

        score = score_article(item)
        if score["relevance_score"] < min_relevance:
            continue
        if score["quality_score"] < min_quality:
            continue
        stats["candidates"] += 1

        event = classify_event(item, score)
        summary = _summarize(item)

        record = {
            "title": title,
            "excerpt": summary["excerpt"],
            "content": item.get("summary") or title,
            "category": event["category"],
            "source": item.get("source", ""),
            "source_url": item.get("url", ""),
            "tags": json.dumps(score["matched_keywords"][:4], ensure_ascii=False),
            "published_at": item.get("published_at") or datetime.now().strftime("%Y-%m-%d"),
            "relevance_score": score["relevance_score"],
            "quality_score": score["quality_score"],
            "impact_direction": event["impact_direction"],
            "impact_intensity": event["impact_intensity"],
            "impact_targets": json.dumps(event["impact_targets"], ensure_ascii=False),
            "event_type": event["event_type"],
            "score_detail": json.dumps(score, ensure_ascii=False),
            "content_hash": item_hash,
            "_item": item,
            "_event": event,
        }
        candidates.append(record)

    candidates.sort(
        key=lambda x: (x["quality_score"], x["relevance_score"], x["published_at"]),
        reverse=True,
    )

    saved = []
    enhanced = 0
    for record in candidates[:limit]:
        if use_ai and enhanced < ai_limit:
            ai = _enhance_with_ai(record["_item"], record["_event"])
            if ai:
                record["excerpt"] = ai.get("excerpt") or record["excerpt"]
                record["category"] = ai.get("category") or record["category"]
                record["tags"] = json.dumps(ai.get("tags") or json.loads(record["tags"]), ensure_ascii=False)
                record["impact_direction"] = ai.get("impact_direction") or record["impact_direction"]
                record["impact_intensity"] = ai.get("impact_intensity") or record["impact_intensity"]
                record["impact_targets"] = json.dumps(
                    ai.get("impact_targets") or json.loads(record["impact_targets"]),
                    ensure_ascii=False,
                )
                record["event_type"] = ai.get("event_type") or record["event_type"]
                enhanced += 1

        clean_record = {k: v for k, v in record.items() if not k.startswith("_")}
        if insert_news(clean_record):
            saved.append(clean_record)
            source_stats.setdefault(clean_record.get("source", "") or "unknown", {"raw": 0, "fresh": 0, "candidates": 0, "saved": 0})["saved"] += 1

    deposited = deposit_knowledge_candidates(saved)
    _record_source_run_stats(source_stats, saved)
    print(f"[信息采集] 原始 {len(raw_items)} 条，候选 {len(candidates)} 条，新增 {len(saved)} 条")
    if deposited:
        print(f"[知识沉淀] 新增 {deposited} 条知识候选")
    return saved


def collect_fresh_information(
    hours: int = DEFAULT_FRESH_HOURS,
    use_ai: bool = True,
    limit: int = 80,
    min_relevance: float = 55,
    min_quality: float = 60,
) -> List[Dict]:
    """生产实时采集入口：只保留最近 N 小时内的高质量行业信息。"""
    max_age_days = age_days_for_hours(hours)
    return collect_information(
        use_trendradar=True,
        use_feeds=True,
        use_html=True,
        use_wechat_search=True,
        use_wechat_exporter=True,
        use_ai=use_ai,
        ai_limit=int(os.getenv("NEWS_AI_ENRICH_LIMIT", "12")),
        limit=limit,
        min_relevance=min_relevance,
        min_quality=min_quality,
        max_age_days=max_age_days,
    )


def _record_source_run_stats(source_stats: Dict[str, Dict], saved: List[Dict]) -> None:
    try:
        from source_discovery import record_source_quality_log
    except Exception:
        return

    scores_by_source = {}
    for record in saved:
        source = record.get("source") or "unknown"
        bucket = scores_by_source.setdefault(source, {"quality": [], "relevance": []})
        bucket["quality"].append(record.get("quality_score") or 0)
        bucket["relevance"].append(record.get("relevance_score") or 0)

    for source, stats in source_stats.items():
        scores = scores_by_source.get(source, {"quality": [], "relevance": []})
        quality = round(sum(scores["quality"]) / len(scores["quality"]), 1) if scores["quality"] else 0
        relevance = round(sum(scores["relevance"]) / len(scores["relevance"]), 1) if scores["relevance"] else 0
        record_source_quality_log(
            source_name=source,
            fetched_count=stats.get("raw", 0),
            fresh_count=stats.get("fresh", 0),
            candidate_count=stats.get("candidates", 0),
            inserted_count=stats.get("saved", 0),
            avg_quality=quality,
            avg_relevance=relevance,
            status="ok" if stats.get("fresh", 0) else "stale",
        )


def deposit_knowledge_candidates(records: List[Dict]) -> int:
    """将标准政策、检测工艺、专业知识类高质量内容自动沉淀到知识库。

    收紧规则（避免将日常行情/价格新闻当成"知识"）：
      1. event_type / category 必须是 政策标准 / 专业知识
      2. quality_score >= 70（更高门槛）
      3. 标题命中专业知识标记（标准号 / 工艺 / 检测 / 标准 / 政策）
      4. 标题不能命中价格行情关键词（"价格行情"、"行情"、"price of down"等）
    """
    if os.getenv("ENABLE_AUTO_KNOWLEDGE_DEPOSIT", "").lower() not in {"1", "true", "yes"}:
        return 0

    deposited = 0
    for record in records:
        if record.get("relevance_score", 0) < 60:
            continue
        if record.get("quality_score", 0) < 70:
            continue
        event_type = record.get("event_type", "")
        category = record.get("category", "")
        if event_type not in ["政策标准", "专业知识"] and category not in ["政策法规", "专业知识"]:
            continue

        title = record.get("title") or ""
        if _looks_like_price_quotation(title):
            continue
        if not _has_knowledge_marker(title):
            continue

        if _knowledge_exists(record["title"], record.get("source_url", "")):
            continue

        knowledge_category = "标准政策" if event_type == "政策标准" or category == "政策法规" else "专业知识"
        insert_knowledge({
            "title": record["title"],
            "content": record.get("excerpt") or record.get("content") or record["title"],
            "category": knowledge_category,
            "tags": record.get("tags", "[]"),
            "source": record.get("source", ""),
            "source_url": record.get("source_url", ""),
            "updated_at": datetime.now().strftime("%Y-%m-%d"),
        })
        deposited += 1
    return deposited


_PRICE_QUOTATION_PATTERNS = [
    "价格行情", "行情价格", "price of down", "价格 行情",
    "今日行情", "本日行情", "日报", "报价",
]


def _looks_like_price_quotation(title: str) -> bool:
    if not title:
        return False
    lower = title.lower()
    for pat in _PRICE_QUOTATION_PATTERNS:
        if pat in lower or pat in title:
            return True
    # "X月X日 ... 行情" 模式
    if re.search(r"\d+月\d+日.*行情", title) or re.search(r"\d+月\d+号.*行情", title):
        return True
    return False


_KNOWLEDGE_MARKERS = [
    "GB/T", "GB ", "T/CFDIA", "EN ", "ISO", "RDS", "IDFB",
    "标准", "政策", "法规", "认证", "检测方法", "工艺",
    "蓬松度", "含绒量", "绒子", "国标", "团体标准", "新国标",
    "技术规范", "操作规程", "实施细则",
    # 基础知识标记（适配"曹宗华的羽绒生活"等科普类公众号）
    "如何", "什么是", "怎样", "为什么", "科普", "百科",
    "选购", "选择", "挑选", "保养", "清洗", "洗涤", "护理",
    "区别", "对比", "比较", "优缺点", "利弊",
    "指南", "攻略", "方法", "技巧", "常识", "知识",
    # 专业问答标记
    "企业常问", "常见问题", "问答", "交流",
    # 问号结尾（问答类文章）
]


def _has_knowledge_marker(title: str) -> bool:
    if not title:
        return False
    # 检查关键词
    if any(marker in title for marker in _KNOWLEDGE_MARKERS):
        return True
    # 问号结尾（问答类知识文章）
    if title.rstrip().endswith('?') or title.rstrip().endswith('？'):
        return True
    return False


def _knowledge_exists(title: str, source_url: str = "") -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        if source_url:
            cursor.execute("SELECT id FROM knowledge WHERE source_url = ? LIMIT 1", (source_url,))
            if cursor.fetchone():
                return True
        cursor.execute("SELECT id FROM knowledge WHERE title = ? LIMIT 1", (title,))
        return cursor.fetchone() is not None


def revalidate_existing_news_dates(max_age_days: int = MAX_NEWS_AGE_DAYS) -> Dict[str, int]:
    """Re-check stored news against original pages so collected_at never poses as published_at."""
    session = requests.Session()
    session.headers.update({
        "User-Agent": "DownInfoAssistant/1.0 (+industry information aggregator)",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, title, source_url, published_at
            FROM news
            WHERE source_url IS NOT NULL AND source_url != ''
        """)
        rows = [dict(row) for row in cursor.fetchall()]

    updated = 0
    deleted = 0
    failed = 0

    for row in rows:
        source_url = row.get("source_url", "")
        try:
            response = session.get(source_url, timeout=12)
            if response.status_code >= 400:
                failed += 1
                continue
            response.encoding = response.apparent_encoding or response.encoding
            detail = _extract_article_detail(response.text)
            verified_date = detail.get("published_at", "")
        except Exception as e:
            failed += 1
            print(f"[日期复核] 原文读取失败 {source_url}: {e}")
            continue

        with get_connection() as conn:
            cursor = conn.cursor()
            if not _is_recent_enough(verified_date, max_age_days=max_age_days):
                cursor.execute("DELETE FROM news WHERE id = ?", (row["id"],))
                deleted += cursor.rowcount
            elif verified_date != row.get("published_at"):
                cursor.execute("UPDATE news SET published_at = ? WHERE id = ?", (verified_date, row["id"]))
                updated += cursor.rowcount
            conn.commit()

    return {"checked": len(rows), "updated": updated, "deleted": deleted, "failed": failed}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="羽绒行业信息采集 MVP")
    parser.add_argument("--no-ai", action="store_true", help="禁用 AI 增强")
    parser.add_argument("--no-trendradar", action="store_true", help="不读取 TrendRadar 本地数据")
    parser.add_argument("--no-feeds", action="store_true", help="不读取 RSS")
    parser.add_argument("--no-html", action="store_true", help="不读取行业 HTML 列表页")
    parser.add_argument("--revalidate-existing", action="store_true", help="复核库内新闻原文发布时间，删除过旧/未知日期新闻")
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--hours", type=int, default=None, help="只采集最近 N 小时内容，生产实时模式建议 48")
    parser.add_argument("--min-relevance", type=float, default=45)
    parser.add_argument("--min-quality", type=float, default=0)
    args = parser.parse_args()

    if args.revalidate_existing:
        result = revalidate_existing_news_dates()
        print(f"[日期复核] 检查 {result['checked']} 条，更新 {result['updated']} 条，删除 {result['deleted']} 条，失败 {result['failed']} 条")
        raise SystemExit(0)

    if args.hours:
        collect_fresh_information(
            hours=args.hours,
            use_ai=not args.no_ai,
            limit=args.limit,
            min_relevance=args.min_relevance,
            min_quality=args.min_quality,
        )
    else:
        collect_information(
            use_trendradar=not args.no_trendradar,
            use_feeds=not args.no_feeds,
            use_html=not args.no_html,
            use_ai=not args.no_ai,
            limit=args.limit,
            min_relevance=args.min_relevance,
            min_quality=args.min_quality,
        )
