#!/usr/bin/env python3
"""金绒网知识采集器 - 从 golddown.cn/know 采集专业知识"""

import re
import time
import requests
from html import unescape
from typing import List, Dict

BASE_URL = "https://www.golddown.cn"
KNOW_URL = f"{BASE_URL}/know"

def _clean_text(text: str) -> str:
    """清理HTML标签和空白"""
    text = re.sub(r'<[^>]+>', ' ', text or '')
    text = unescape(text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def _deduplicate_sentences(text: str) -> str:
    """移除重复句子"""
    if not text:
        return ''
    text = re.sub(r'\s+', ' ', text).strip()
    if '； ' in text:
        parts = text.split('；')
        seen_parts = set()
        unique_parts = []
        for part in parts:
            part = part.strip()
            if not part:
                continue
            if part in seen_parts:
                continue
            is_suffix = False
            for prev in unique_parts:
                if prev.endswith(part) and len(part) < len(prev):
                    is_suffix = True
                    break
            if not is_suffix:
                seen_parts.add(part)
                unique_parts.append(part)
        text = '；'.join(unique_parts)
        if not text.endswith('；') and not text.endswith('。'):
            text += '；'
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
    return ''.join(unique)

def _clean_content(text: str, max_len: int = 2000) -> str:
    """清理内容用于存储"""
    if not text:
        return ''
    text = _clean_text(text)
    text = _deduplicate_sentences(text)
    if len(text) > max_len:
        text = text[:max_len]
        last_period = max(text.rfind('。'), text.rfind('！'), text.rfind('？'))
        if last_period > max_len * 0.8:
            text = text[:last_period + 1]
    return text

def _extract_category_from_title(title: str) -> str:
    """从标题推断知识分类"""
    title_lower = title.lower()
    if any(kw in title for kw in ['标准', 'GB', 'QB', 'EN', '检测', '检验']):
        return '行业标准'
    if any(kw in title for kw in ['工艺', '加工', '生产']):
        return '加工工艺'
    if any(kw in title for kw in ['政策', '法规', '监管']):
        return '政策法规'
    if any(kw in title for kw in ['检测', '测试', '方法']):
        return '检测方法'
    return '专业知识'

def fetch_knowledge_list(max_items: int = 30) -> List[Dict]:
    """获取金绒网知识文章列表"""
    session = requests.Session()
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
        'Accept': 'text/html,application/xhtml+xml',
    })

    try:
        resp = session.get(KNOW_URL, timeout=15)
        resp.encoding = resp.apparent_encoding
        html = resp.text
    except Exception as e:
        print(f"[金绒知识] 获取列表失败: {e}")
        return []

    # 提取文章链接
    pattern = r'href=["\'](/detail/(\d+)\.html)["\']'
    matches = re.findall(pattern, html)

    # 去重
    seen_ids = set()
    articles = []
    for url, article_id in matches:
        if article_id in seen_ids:
            continue
        seen_ids.add(article_id)
        articles.append({
            'id': article_id,
            'url': f"{BASE_URL}{url}",
        })
        if len(articles) >= max_items:
            break

    print(f"[金绒知识] 发现 {len(articles)} 篇文章")
    return articles

def fetch_article_detail(url: str) -> Dict:
    """获取文章详情"""
    session = requests.Session()
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
    })

    try:
        resp = session.get(url, timeout=15)
        resp.encoding = resp.apparent_encoding
        html = resp.text
    except Exception as e:
        print(f"[金绒知识] 获取详情失败 {url}: {e}")
        return {}

    # 提取标题 - 优先使用金绒网特定class
    title = ''
    # 模式1: 金绒网文章标题 class="general-content-title"
    title_match = re.search(r'<div[^>]+class="general-content-title"[^>]*>([^<]+)</div>', html)
    if title_match:
        title = _clean_text(title_match.group(1))
    # 模式2: h1标签
    if not title:
        title_match = re.search(r'<h1[^>]*>([^<]+)</h1>', html)
        if title_match:
            title = _clean_text(title_match.group(1))
    # 模式3: title标签（备用，去掉网站名称）
    if not title:
        title_match = re.search(r'<title>([^|<]+)', html)
        if title_match:
            title = _clean_text(title_match.group(1)).strip()

    # 提取内容 - 优先使用金绒网特定结构
    content = ''
    # 模式1: 金绒网文章内容 id="content" 或 class="general-article"
    content_match = re.search(r'<div[^>]+id="content"[^>]*>([\s\S]+?)</div>\s*(?:</div>|<div[^>]+class="sidebar|$)', html)
    if content_match:
        content = _clean_text(content_match.group(1))
    # 模式2: class="general-article"
    if not content or len(content) < 100:
        content_match = re.search(r'<div[^>]+class="general-article"[^>]*>([\s\S]+?)</div>', html)
        if content_match:
            content = _clean_text(content_match.group(1))
    # 模式3: article标签
    if not content or len(content) < 100:
        content_match = re.search(r'<article[^>]*>([\s\S]+?)</article>', html)
        if content_match:
            content = _clean_text(content_match.group(1))
    # 模式4: 查找正文区域（最后手段）
    if not content or len(content) < 100:
        clean_html = re.sub(r'<(script|style|nav|header|footer)[^>]*>[\s\S]*?</\1>', '', html)
        text = _clean_text(clean_html)
        if len(text) > 200:
            content = text

    content = _clean_content(content)

    if not title or len(content) < 50:
        return {}

    return {
        'title': title,
        'content': content,
        'source': '金绒网',
        'source_url': url,
    }

def collect_golddown_knowledge(max_items: int = 20) -> List[Dict]:
    """采集金绒网知识文章"""
    articles = fetch_knowledge_list(max_items)
    results = []

    for i, article in enumerate(articles):
        print(f"[金绒知识] 采集 {i+1}/{len(articles)}: {article['url']}")
        detail = fetch_article_detail(article['url'])
        if detail:
            detail['category'] = _extract_category_from_title(detail['title'])
            results.append(detail)
        time.sleep(0.5)  # 避免请求过快

    print(f"[金绒知识] 成功采集 {len(results)} 篇知识文章")
    return results

def save_to_database(items: List[Dict]) -> int:
    """保存到数据库"""
    import json
    from database import insert_knowledge

    saved = 0
    for item in items:
        try:
            insert_knowledge({
                'title': item['title'],
                'content': item['content'],
                'category': item['category'],
                'tags': json.dumps(item.get('tags', []), ensure_ascii=False),
                'source': item['source'],
                'source_url': item['source_url'],
            })
            saved += 1
        except Exception as e:
            print(f"[金绒知识] 保存失败: {e}")

    return saved

if __name__ == '__main__':
    import sys
    sys.path.insert(0, '/Users/huang/Documents/MyProject/DownInfoAssistant/backend')

    max_items = int(sys.argv[1]) if len(sys.argv) > 1 else 20

    print(f"[金绒知识] 开始采集，最多 {max_items} 篇")
    items = collect_golddown_knowledge(max_items)

    if items:
        saved = save_to_database(items)
        print(f"[金绒知识] 保存 {saved} 条到数据库")
