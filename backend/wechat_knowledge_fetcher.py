#!/usr/bin/env python3
"""微信知识采集器 - 从搜狗微信搜索采集指定公众号文章"""

import re
import time
import json
import requests
from html import unescape
from typing import List, Dict, Optional
from datetime import datetime

SOGOU_WEIXIN_URL = "https://weixin.sogou.com/weixin"

# 默认公众号列表
DEFAULT_ACCOUNTS = [
    "曹宗华的羽绒生活",
]


def _clean_text(text: str) -> str:
    """清理HTML标签和空白"""
    text = re.sub(r'<[^>]+>', ' ', text or '')
    text = unescape(text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def _extract_sogou_blocks(html: str) -> List[str]:
    """提取搜狗微信搜索结果块"""
    pattern = r'<li[^>]*id=["\']sogou_vr_11002601_box_\d+["\'][\s\S]*?</li>'
    return re.findall(pattern, html)


def _extract_field(block: str, pattern: str) -> str:
    """从结果块提取字段"""
    match = re.search(pattern, block)
    return _clean_text(match.group(1)) if match else ''


def _resolve_wechat_link(session: requests.Session, url: str) -> str:
    """解析微信跳转链接，获取真实mp.weixin.qq.com链接"""
    try:
        # 搜狗微信搜索结果的链接是跳转链接
        # 需要访问后获取真实URL
        resp = session.get(url, timeout=10, allow_redirects=False)
        if resp.status_code == 302:
            location = resp.headers.get('Location', '')
            if 'mp.weixin.qq.com' in location:
                return location
        # 如果没有跳转，尝试从HTML中提取
        match = re.search(r'url\s*=\s*["\']([^"\']+mp\.weixin\.qq\.com[^"\']+)["\']', resp.text)
        if match:
            return match.group(1)
    except Exception as e:
        print(f"[微信知识] 解析链接失败: {e}")
    return url


def search_wechat_articles(
    account: str,
    max_items: int = 10,
    session: Optional[requests.Session] = None
) -> List[Dict]:
    """搜索指定公众号的文章"""
    if session is None:
        session = requests.Session()

    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
        'Accept': 'text/html,application/xhtml+xml',
    })

    # 搜狗微信搜索 - type=1表示搜公众号，type=2表示搜文章
    search_url = f"{SOGOU_WEIXIN_URL}?type=2&query={requests.utils.quote(account)}"

    try:
        resp = session.get(search_url, timeout=15)
        resp.encoding = resp.apparent_encoding or 'utf-8'

        # 检查是否被反爬
        if 'antispider' in resp.url or 'antispider' in resp.text:
            print(f"[微信知识] 触发搜狗反爬，跳过 {account}")
            return []

        blocks = _extract_sogou_blocks(resp.text)
        if not blocks:
            print(f"[微信知识] 未找到 {account} 的文章")
            return []

        articles = []
        for block in blocks[:max_items]:
            # 提取标题
            title = _extract_field(block, r'<h3[^>]*>([\s\S]*?)</h3>')
            # 提取链接
            href = _extract_field(block, r'href=["\']([^"\']+)["\']')
            # 提取摘要
            summary = _extract_field(block, r'<p[^>]+class="txt-info"[^>]*>([\s\S]*?)</p>')
            # 提取公众号名
            source_account = _extract_field(block, r'account_name_.*?>([^<]+)<')

            if title and href:
                # 解析真实微信链接
                real_url = href
                if 'weixin.sogou.com' in href:
                    real_url = _resolve_wechat_link(session, href)

                articles.append({
                    'title': title,
                    'summary': summary,
                    'source': f"微信公众号-{source_account or account}",
                    'source_url': real_url,
                })

        print(f"[微信知识] 找到 {len(articles)} 篇 {account} 的文章")
        return articles

    except Exception as e:
        print(f"[微信知识] 搜索 {account} 失败: {e}")
        return []


def fetch_wechat_article_content(url: str, session: Optional[requests.Session] = None) -> str:
    """获取微信文章正文内容"""
    if session is None:
        session = requests.Session()

    if 'mp.weixin.qq.com' not in url:
        return ''

    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
    })

    try:
        resp = session.get(url, timeout=15)
        resp.encoding = resp.apparent_encoding or 'utf-8'
        html = resp.text

        # 提取正文 - 微信公众号文章使用 js_content
        content = ''
        match = re.search(r'<div[^>]+id="js_content"[^>]*>([\s\S]+?)</div>\s*(?:</div|$)', html)
        if match:
            content = _clean_text(match.group(1))
        else:
            # 备用模式
            match = re.search(r'<div[^>]+class="rich_media_content"[^>]*>([\s\S]+?)</div>', html)
            if match:
                content = _clean_text(match.group(1))

        # 清理内容
        if content:
            # 移除过多空白
            content = re.sub(r'\s+', ' ', content)
            # 截断
            if len(content) > 2000:
                content = content[:2000]
                last_period = max(content.rfind('。'), content.rfind('！'), content.rfind('？'))
                if last_period > 1500:
                    content = content[:last_period + 1]

        return content

    except Exception as e:
        print(f"[微信知识] 获取文章内容失败 {url}: {e}")
        return ''


def collect_wechat_knowledge(
    accounts: List[str] = None,
    max_per_account: int = 5
) -> List[Dict]:
    """采集指定公众号的文章作为知识"""
    accounts = accounts or DEFAULT_ACCOUNTS
    session = requests.Session()
    results = []

    for account in accounts:
        print(f"[微信知识] 采集公众号: {account}")
        articles = search_wechat_articles(account, max_per_account, session)

        for article in articles:
            # 获取正文内容
            content = fetch_wechat_article_content(article['source_url'], session)
            if not content:
                content = article.get('summary', '')

            if len(content) < 50:
                continue

            # 从标题推断分类
            category = _infer_category(article['title'])

            results.append({
                'title': article['title'],
                'content': content,
                'category': category,
                'tags': [],
                'source': article['source'],
                'source_url': article['source_url'],
            })

            time.sleep(0.5)

        time.sleep(1)  # 账号间间隔

    print(f"[微信知识] 成功采集 {len(results)} 篇知识文章")
    return results


def _infer_category(title: str) -> str:
    """从标题推断知识分类"""
    if any(kw in title for kw in ['标准', 'GB', 'QB', 'EN', '检测', '检验']):
        return '行业标准'
    if any(kw in title for kw in ['工艺', '加工', '生产']):
        return '加工工艺'
    if any(kw in title for kw in ['政策', '法规', '监管']):
        return '政策法规'
    if any(kw in title for kw in ['检测', '测试', '方法']):
        return '检测方法'
    return '专业知识'


def save_to_database(items: List[Dict]) -> int:
    """保存到数据库"""
    import sys
    sys.path.insert(0, '/Users/huang/Documents/MyProject/DownInfoAssistant/backend')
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
            print(f"[微信知识] 保存失败: {e}")

    return saved


if __name__ == '__main__':
    import sys

    # 命令行参数：公众号名或数量
    accounts = []
    max_items = 10

    args = sys.argv[1:]
    for arg in args:
        if arg.isdigit():
            max_items = int(arg)
        else:
            accounts.append(arg)

    if not accounts:
        accounts = DEFAULT_ACCOUNTS

    print(f"[微信知识] 开始采集，公众号: {accounts}，每号最多 {max_items} 篇")
    items = collect_wechat_knowledge(accounts, max_items)

    if items:
        saved = save_to_database(items)
        print(f"[微信知识] 保存 {saved} 条到数据库")
