"""
NewsCrawler 微信文章接入适配器。

第一阶段目标：
- 接收微信公众号文章 URL 队列。
- 调用 NanmiCoder/NewsCrawler 的 WeChatNewsCrawler 提取内容。
- 复用本项目的质量评分、事件分类、新闻入库和公众号源反向入库。

NewsCrawler 不作为强依赖；未安装时队列项会明确失败，方便运维接入依赖。
"""

import hashlib
from html import unescape
import json
import os
import re
import sys
from datetime import datetime
from typing import Dict, List, Optional

from database import (
    enqueue_news_urls,
    get_news_url_queue,
    init_db,
    insert_news,
    update_news_url_queue_item,
)


WECHAT_URL_RE = re.compile(r"https?://mp\.weixin\.qq\.com/s(?:/[A-Za-z0-9_\-]+|\?[^\s\"'<>]+)")


class NewsCrawlerUnavailable(RuntimeError):
    """Raised when NewsCrawler is not installed or not importable."""


def _ensure_newscrawler_path():
    path = os.getenv("NEWSCRAWLER_PATH", "").strip()
    if path and path not in sys.path:
        sys.path.insert(0, path)


def _load_wechat_crawler():
    _ensure_newscrawler_path()
    try:
        from news_crawler.wechat_news import WeChatNewsCrawler
        return WeChatNewsCrawler
    except Exception as exc:
        raise NewsCrawlerUnavailable(
            "NewsCrawler 未安装或 NEWSCRAWLER_PATH 未配置，无法导入 news_crawler.wechat_news.WeChatNewsCrawler"
        ) from exc


def extract_wechat_urls(text: str) -> List[str]:
    """从粘贴文本中提取微信公众号文章 URL。"""
    urls = WECHAT_URL_RE.findall(text or "")
    deduped = []
    seen = set()
    for url in urls:
        normalized = url.strip()
        if normalized in seen:
            continue
        seen.add(normalized)
        deduped.append(normalized)
    return deduped


def enqueue_wechat_urls(text: str, source_name: Optional[str] = None, priority: int = 20) -> Dict:
    init_db()
    urls = extract_wechat_urls(text)
    result = enqueue_news_urls(urls, platform="wechat", source_name=source_name, priority=priority, task_type="article")
    return {**result, "totalUrls": len(urls)}


def enqueue_wechat_source_discovery_tasks(limit: int = 20) -> Dict:
    """为待接入公众号生成文章发现任务。

    这些任务不会直接抓文章；它们提醒/承载下一步通过微信搜一搜或 NewsCrawler 扩展能力发现文章 URL。
    """
    init_db()
    from database import get_connection
    from source_discovery import init_source_table

    init_source_table()
    urls = []
    names = []
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT name
            FROM news_sources
            WHERE source_type = 'wechat'
              AND status IN ('pending', 'active')
            ORDER BY authority DESC, quality_score DESC
            LIMIT ?
        """, (limit,))
        for row in cursor.fetchall():
            name = row["name"]
            urls.append(f"wechat-search://{name}")
            names.append(name)

    result = enqueue_news_urls(urls, platform="wechat", source_name=None, priority=5, task_type="source_discovery")
    return {**result, "sources": names}


def _flatten_texts(result: Dict) -> str:
    texts = result.get("texts")
    if isinstance(texts, list) and texts:
        return "\n\n".join(str(text).strip() for text in texts if str(text).strip())

    contents = result.get("contents")
    if isinstance(contents, list):
        parts = []
        for item in contents:
            if isinstance(item, dict) and item.get("type") == "text":
                content = str(item.get("content", "")).strip()
                if content:
                    parts.append(content)
        if parts:
            return "\n\n".join(parts)

    return ""


def _parse_publish_time(value: str) -> str:
    if not value:
        return ""
    if str(value).isdigit() and len(str(value)) >= 10:
        try:
            return datetime.fromtimestamp(int(str(value)[:10])).strftime("%Y-%m-%d")
        except (ValueError, OSError):
            return ""
    match = re.search(r"\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2}", value)
    if not match:
        return ""
    numbers = re.findall(r"\d+", match.group(0))
    if len(numbers) < 3:
        return ""
    try:
        return datetime(int(numbers[0]), int(numbers[1]), int(numbers[2])).strftime("%Y-%m-%d")
    except ValueError:
        return ""


def _content_hash(title: str, url: str) -> str:
    return hashlib.sha256(f"{title}|{url}".strip().lower().encode("utf-8")).hexdigest()


def _clean_html_text(value: str) -> str:
    value = re.sub(r"<script[\s\S]*?</script>", " ", value or "", flags=re.IGNORECASE)
    value = re.sub(r"<style[\s\S]*?</style>", " ", value, flags=re.IGNORECASE)
    value = re.sub(r"<[^>]+>", " ", value)
    value = unescape(value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def _decode_js_text(value: str) -> str:
    value = value or ""
    value = value.replace("\\/", "/").replace("\\'", "'").replace('\\"', '"')
    value = value.replace("\\n", "\n").replace("\\r", "\r").replace("\\t", "\t")
    value = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), value)
    return _clean_html_text(value)


def _extract_js_value(html: str, names: List[str]) -> str:
    for name in names:
        patterns = [
            rf"var\s+{name}\s*=\s*htmlDecode\((['\"])([\s\S]*?)\1\)\s*;",
            rf"window\.{name}\s*=\s*htmlDecode\((['\"])([\s\S]*?)\1\)\s*;",
            rf"var\s+{name}\s*=\s*(['\"])([\s\S]*?)\1(?:\.html\(false\))?\s*;",
            rf"window\.{name}\s*=\s*(['\"])([\s\S]*?)\1(?:\.html\(false\))?\s*;",
        ]
        for pattern in patterns:
            match = re.search(pattern, html)
            if match:
                return _decode_js_text(match.group(2))
    return ""


def _extract_meta_content(html: str, keys: List[str]) -> str:
    for key in keys:
        pattern = rf'<meta[^>]+(?:name|property)=["\']{re.escape(key)}["\'][^>]+content=["\']([^"\']+)["\']'
        match = re.search(pattern, html, flags=re.IGNORECASE)
        if match:
            return _clean_html_text(match.group(1))
    return ""


def parse_wechat_html(html: str, url: str, fallback_source: Optional[str] = None) -> Dict:
    """解析可直接访问的微信公众号文章 HTML，作为 NewsCrawler 的生产兜底。"""
    title = (
        _extract_js_value(html, ["msg_title"])
        or _extract_meta_content(html, ["og:title", "twitter:title"])
        or _extract_meta_content(html, ["description"])[:80]
    )
    source_name = (
        _extract_js_value(html, ["nickname"])
        or _extract_meta_content(html, ["og:article:author"])
        or fallback_source
        or "微信公众号"
    )
    publish_time = (
        _extract_js_value(html, ["publish_time"])
        or _extract_js_value(html, ["ct"])
        or _extract_meta_content(html, ["article:published_time"])
    )
    published_at = _parse_publish_time(publish_time)

    content = ""
    content_match = re.search(
        r'<div[^>]+id=["\']js_content["\'][^>]*>([\s\S]*?)</div>\s*(?:<script|<div[^>]+id=["\']js_sg_bar)',
        html,
        flags=re.IGNORECASE,
    )
    if content_match:
        content = _clean_html_text(content_match.group(1))
    if not content:
        content = _extract_meta_content(html, ["description", "og:description"])

    return {
        "title": title.strip(),
        "content": content.strip(),
        "excerpt": content[:120] if content else title[:80],
        "source": source_name.strip(),
        "source_url": url,
        "published_at": published_at,
        "raw": {"adapter": "wechat_html"},
    }


def crawl_wechat_html(url: str, fallback_source: Optional[str] = None) -> Dict:
    import requests

    response = requests.get(
        url,
        timeout=20,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    response.raise_for_status()
    response.encoding = response.apparent_encoding or response.encoding
    if "wappoc_appmsgcaptcha" in response.url or "请输入验证码" in response.text:
        raise ValueError("微信文章触发验证码，需要改用浏览器/NewsCrawler 登录态或人工重新提供可访问链接")
    return parse_wechat_html(response.text, url, fallback_source=fallback_source)


def normalize_newscrawler_result(result: Dict, url: str, fallback_source: Optional[str] = None) -> Dict:
    meta = result.get("meta_info") or {}
    source_name = (
        meta.get("account_name")
        or meta.get("author_name")
        or result.get("account_name")
        or result.get("source")
        or fallback_source
        or "微信公众号"
    )
    title = result.get("title") or meta.get("title") or ""
    content = _flatten_texts(result)
    published_at = _parse_publish_time(meta.get("publish_time") or result.get("publish_time") or "")

    return {
        "title": title.strip(),
        "content": content,
        "excerpt": content[:120] if content else title[:80],
        "source": str(source_name).strip(),
        "source_url": result.get("news_url") or url,
        "published_at": published_at,
        "raw": result,
    }


def _score_and_classify(article: Dict) -> Dict:
    from information_collector import classify_event, score_article

    item = {
        "title": article["title"],
        "summary": article.get("excerpt") or article.get("content", "")[:200],
        "source": article["source"],
        "published_at": article["published_at"],
        "authority": 80,
    }
    score = score_article(item)
    event = classify_event(item, score)
    return {"score": score, "event": event}


def upsert_wechat_source(source_name: str, article_url: str, score: Dict) -> None:
    """将文章反向沉淀为公众号源。"""
    if not source_name:
        return

    from database import get_connection
    from source_discovery import init_source_table

    init_source_table()
    source_url = f"wechat://{source_name}"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, content_count, quality_score, relevance_score FROM news_sources WHERE url = ?", (source_url,))
        row = cursor.fetchone()
        if row:
            content_count = int(row["content_count"] or 0) + 1
            quality = round(((row["quality_score"] or 0) * (content_count - 1) + score["quality_score"]) / content_count, 1)
            relevance = round(((row["relevance_score"] or 0) * (content_count - 1) + score["relevance_score"]) / content_count, 1)
            status = "active" if relevance >= 65 and quality >= 65 and content_count >= 1 else "pending"
            cursor.execute("""
                UPDATE news_sources
                SET content_count = ?, quality_score = ?, relevance_score = ?, status = ?,
                    last_crawled = ?, notes = ?
                WHERE id = ?
            """, (
                content_count,
                quality,
                relevance,
                status,
                now,
                f"最近文章：{article_url}",
                row["id"],
            ))
        else:
            cursor.execute("""
                INSERT INTO news_sources
                (name, url, category, source_type, authority, collect_method, quality_score,
                 relevance_score, content_count, status, last_crawled, created_at, notes)
                VALUES (?, ?, ?, 'wechat', 80, 'manual_url', ?, ?, 1, 'pending', ?, ?, ?)
            """, (
                source_name,
                source_url,
                "微信公众号-发现",
                score["quality_score"],
                score["relevance_score"],
                now,
                now,
                f"由微信文章反向发现：{article_url}",
            ))
        conn.commit()


def ingest_wechat_url(url: str, fallback_source: Optional[str] = None) -> Dict:
    adapter = "newscrawler_wechat"
    try:
        WeChatNewsCrawler = _load_wechat_crawler()
        crawler = WeChatNewsCrawler(url)
        raw_result = crawler.run()
        if not isinstance(raw_result, dict):
            raise ValueError("NewsCrawler 返回结果不是 JSON dict")
        article = normalize_newscrawler_result(raw_result, url, fallback_source=fallback_source)
    except Exception as crawler_error:
        article = crawl_wechat_html(url, fallback_source=fallback_source)
        adapter = "wechat_html_fallback"
        article["raw"]["crawler_error"] = str(crawler_error)

    if not article["title"] or not article["content"]:
        raise ValueError("文章标题或正文为空")
    if not article["published_at"]:
        raise ValueError("无法从文章中提取可信发布时间")
    from information_collector import _is_recent_enough
    if not _is_recent_enough(article["published_at"]):
        raise ValueError(f"微信文章过旧或日期异常: {article['published_at']}")

    scored = _score_and_classify(article)
    score = scored["score"]
    if score["relevance_score"] < 45 or score["quality_score"] < 30:
        raise ValueError(f"文章相关性不足: {json.dumps(score, ensure_ascii=False)}")

    event = scored["event"]
    record = {
        "title": article["title"],
        "excerpt": article["excerpt"],
        "content": article["content"],
        "category": event["category"],
        "source": article["source"],
        "source_url": article["source_url"],
        "tags": json.dumps(score["matched_keywords"][:6], ensure_ascii=False),
        "published_at": article["published_at"],
        "relevance_score": score["relevance_score"],
        "quality_score": score["quality_score"],
        "impact_direction": event["impact_direction"],
        "impact_intensity": event["impact_intensity"],
        "impact_targets": json.dumps(event["impact_targets"], ensure_ascii=False),
        "event_type": event["event_type"],
        "score_detail": json.dumps({**score, "adapter": adapter}, ensure_ascii=False),
        "content_hash": _content_hash(article["title"], article["source_url"]),
    }
    article_id = insert_news(record)
    upsert_wechat_source(article["source"], article["source_url"], score)

    return {"articleId": article_id, "title": article["title"], "source": article["source"]}


def process_wechat_queue(limit: int = 10, include_discovery_tasks: bool = False) -> Dict:
    init_db()
    rows = get_news_url_queue(status="pending", limit=max(limit * 3, limit))
    if not include_discovery_tasks:
        rows = [
            row for row in rows
            if row.get("task_type") == "article"
            and not str(row.get("url", "")).startswith("wechat-search://")
        ][:limit]
    else:
        rows = rows[:limit]
    stats = {"processed": 0, "success": 0, "failed": 0, "items": []}

    for row in rows:
        queue_id = row["id"]
        if row.get("task_type") == "source_discovery" or str(row.get("url", "")).startswith("wechat-search://"):
            update_news_url_queue_item(
                queue_id,
                status="needs_url",
                attempts=(row.get("attempts") or 0) + 1,
                last_error="这是公众号文章发现任务：请在微信搜一搜中找到该公众号近期文章 URL，粘贴到上方文章 URL 队列。",
            )
            stats["failed"] += 1
            stats["processed"] += 1
            stats["items"].append({"id": queue_id, "status": "needs_url", "error": "需要先补充公众号文章 URL"})
            continue

        update_news_url_queue_item(queue_id, status="running", attempts=(row.get("attempts") or 0) + 1)
        try:
            result = ingest_wechat_url(row["url"], fallback_source=row.get("source_name"))
            update_news_url_queue_item(queue_id, status="done", article_id=result.get("articleId"), last_error=None)
            stats["success"] += 1
            stats["items"].append({"id": queue_id, "status": "done", **result})
        except Exception as exc:
            update_news_url_queue_item(queue_id, status="failed", last_error=str(exc)[:500])
            stats["failed"] += 1
            stats["items"].append({"id": queue_id, "status": "failed", "error": str(exc)})
        finally:
            stats["processed"] += 1

    return stats


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="微信公众号文章 URL 队列接入")
    parser.add_argument("--enqueue", help="从文本中提取并加入微信文章 URL")
    parser.add_argument("--source-name", help="人工指定公众号/来源名称")
    parser.add_argument("--process", action="store_true", help="处理 pending 队列")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()

    if args.enqueue:
        print(enqueue_wechat_urls(args.enqueue, source_name=args.source_name))
    elif args.process:
        print(process_wechat_queue(limit=args.limit))
    else:
        parser.print_help()
