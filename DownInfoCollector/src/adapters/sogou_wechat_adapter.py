"""
Sogou 微信搜索适配器

通过搜狗微信搜索（weixin.sogou.com）采集微信公众号文章元数据。
支持按账号名搜索和按关键词搜索。

注意：Sogou 微信搜索可以获取标题、摘要、时间、账号名，
但文章跳转链接有反爬虫保护，无法直接获取 mp.weixin.qq.com 原文链接。
"""

import asyncio
import re
import base64
import hashlib
import html as html_module
import urllib.parse
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any, AsyncIterator
from html.parser import HTMLParser

from ..collector.base import BaseAdapter
from ..storage.models import Article, CrawlingTask, Platform, ContentType


# 重点监控的羽绒行业微信公众号
DOWN_WECHAT_ACCOUNTS = [
    "金绒golddown",       # 每日金绒早报，行业标杆
    "羽绒风向标",
    "唐贸羽绒城",
    "再生羽绒资讯",
    "金鹅数据",
    "中羽协",
    "禽业新资讯",
    "鸭崽羽绒",
]

# 微信搜索关键词（补充账号搜索的覆盖面）
DOWN_WECHAT_KEYWORDS = [
    "羽绒早报",
    "羽绒行情",
    "鹅绒价格",
    "羽绒产业",
    "羽绒出口",
]


class _SogouHTMLParser(HTMLParser):
    """解析 Sogou 微信搜索结果页面"""

    def __init__(self):
        super().__init__()
        self.articles: List[Dict[str, Any]] = []
        self._current: Optional[Dict[str, Any]] = None
        self._in_title = False
        self._in_account = False
        self._in_abstract = False
        self._in_time = False
        self._depth = 0
        self._tag_stack: List[str] = []

    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)
        cls = attrs_dict.get("class", "")
        self._tag_stack.append(tag)

        # 文章条目开始
        if tag == "div" and "news-box" in cls:
            self._current = {"title": "", "account": "", "abstract": "", "time": "", "url": ""}

        if self._current is None:
            return

        # 标题链接
        if tag == "a" and "news-title" in cls:
            self._in_title = True
            href = attrs_dict.get("href", "")
            if href:
                self._current["url"] = href

        # 账号名
        if tag == "a" and "account" in cls:
            self._in_account = True

        # 摘要
        if tag == "p" and "news-summary" in cls:
            self._in_abstract = True

        # 时间
        if tag == "span" and "s2" in cls:
            self._in_time = True

    def handle_endtag(self, tag):
        if self._tag_stack:
            self._tag_stack.pop()

        if tag == "a" and self._in_title:
            self._in_title = False
        if tag == "a" and self._in_account:
            self._in_account = False
        if tag == "p" and self._in_abstract:
            self._in_abstract = False
        if tag == "span" and self._in_time:
            self._in_time = False

        # 文章条目结束
        if tag == "div" and self._current:
            if self._current.get("title"):
                self.articles.append(self._current)
                self._current = None

    def handle_data(self, data):
        if self._current is None:
            return
        data = data.strip()
        if not data:
            return

        if self._in_title:
            self._current["title"] += data
        elif self._in_account:
            self._current["account"] += data
        elif self._in_abstract:
            self._current["abstract"] += data
        elif self._in_time:
            self._current["time"] += data


def _parse_sogou_time(time_str: str) -> datetime:
    """解析 Sogou 返回的时间字符串"""
    time_str = time_str.strip()
    now = datetime.now()

    try:
        # 格式: "X天前"
        m = re.match(r"(\d+)天前", time_str)
        if m:
            return now - timedelta(days=int(m.group(1)))

        # 格式: "X小时前"
        m = re.match(r"(\d+)小时前", time_str)
        if m:
            return now - timedelta(hours=int(m.group(1)))

        # 格式: "X分钟前"
        m = re.match(r"(\d+)分钟前", time_str)
        if m:
            return now - timedelta(minutes=int(m.group(1)))

        # 格式: "昨天"
        if "昨天" in time_str:
            return now - timedelta(days=1)

        # 格式: "MM-DD" 或 "YYYY-MM-DD"
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", time_str)
        if m:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))

        m = re.match(r"(\d{2})-(\d{2})", time_str)
        if m:
            return datetime(now.year, int(m.group(1)), int(m.group(2)))

    except Exception:
        pass

    return now


class SogouWeChatAdapter(BaseAdapter):
    """
    Sogou 微信搜索适配器

    通过搜狗微信搜索采集公众号文章元数据（标题、摘要、时间、账号）。
    不依赖 Playwright，使用 urllib 直接请求。
    """

    platform = Platform.WECHAT

    SEARCH_URL = "https://weixin.sogou.com/weixin"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": "https://weixin.sogou.com/",
        }

    async def crawl(self, task: CrawlingTask) -> AsyncIterator[Article]:
        accounts = task.params.get("accounts", DOWN_WECHAT_ACCOUNTS)
        keywords = task.params.get("keywords", DOWN_WECHAT_KEYWORDS)
        limit = task.params.get("limit", 5)

        # 按账号搜索
        for account in accounts:
            articles = await self.search_account(account, limit)
            for article in articles:
                yield article

        # 按关键词搜索（补充覆盖）
        for keyword in keywords:
            articles = await self.search_keyword(keyword, limit)
            for article in articles:
                yield article

    async def search_account(self, account_name: str, limit: int = 5) -> List[Article]:
        """
        搜索指定公众号的最新文章

        Args:
            account_name: 公众号名称，如 "金绒golddown"
            limit: 返回数量

        Returns:
            文章列表（含标题、摘要、时间，无完整正文）
        """
        # type=2 搜索文章，type=1 搜索账号
        params = urllib.parse.urlencode({
            "type": "2",
            "query": account_name,
            "ie": "utf8",
        })
        url = f"{self.SEARCH_URL}?{params}"
        raw_items = await self._fetch_search_results(url)

        # 过滤：只保留来自该账号的文章
        filtered = [
            item for item in raw_items
            if account_name.lower() in item.get("account", "").lower()
            or item.get("account", "") == account_name
        ]

        # 如果过滤后太少，放宽：保留所有结果（搜索词本身已经定向）
        if len(filtered) < 2:
            filtered = raw_items

        articles = [
            self._item_to_article(item, source_query=account_name)
            for item in filtered[:limit]
        ]
        articles = [a for a in articles if a is not None]

        print(f"[SogouWeChat] 账号 '{account_name}' -> {len(articles)} 条")
        return articles

    async def search_keyword(self, keyword: str, limit: int = 5) -> List[Article]:
        """
        按关键词搜索微信文章

        Args:
            keyword: 搜索关键词
            limit: 返回数量

        Returns:
            文章列表
        """
        params = urllib.parse.urlencode({
            "type": "2",
            "query": keyword,
            "ie": "utf8",
        })
        url = f"{self.SEARCH_URL}?{params}"
        raw_items = await self._fetch_search_results(url)

        articles = [
            self._item_to_article(item, source_query=keyword)
            for item in raw_items[:limit]
        ]
        articles = [a for a in articles if a is not None]

        print(f"[SogouWeChat] 关键词 '{keyword}' -> {len(articles)} 条")
        return articles

    async def search_all(
        self,
        accounts: Optional[List[str]] = None,
        keywords: Optional[List[str]] = None,
        limit_per_query: int = 5,
    ) -> List[Article]:
        """采集所有账号和关键词，并异步解析真实 WeChat URL"""
        accounts = accounts or DOWN_WECHAT_ACCOUNTS
        keywords = keywords or DOWN_WECHAT_KEYWORDS
        all_articles: List[Article] = []
        seen_titles: set = set()
        captcha_strikes = 0

        for account in accounts:
            if captcha_strikes >= 2:
                print(f"[SogouWeChat] 连续 CAPTCHA，跳过剩余账号")
                break
            results = await self.search_account(account, limit_per_query)
            if not results:
                captcha_strikes += 1
            else:
                captcha_strikes = 0
            for article in results:
                if article.title not in seen_titles:
                    seen_titles.add(article.title)
                    all_articles.append(article)
            await asyncio.sleep(3.0)

        captcha_strikes = 0
        for keyword in keywords:
            if captcha_strikes >= 2:
                print(f"[SogouWeChat] 连续 CAPTCHA，跳过剩余关键词")
                break
            results = await self.search_keyword(keyword, limit_per_query)
            if not results:
                captcha_strikes += 1
            else:
                captcha_strikes = 0
            for article in results:
                if article.title not in seen_titles:
                    seen_titles.add(article.title)
                    all_articles.append(article)
            await asyncio.sleep(3.0)

        # 异步解析 Sogou 跳转链接 -> 真实 mp.weixin.qq.com URL
        if all_articles:
            await self._resolve_weixin_urls(all_articles)

        return all_articles

    async def _resolve_weixin_urls(self, articles: List[Article]) -> None:
        """将 Sogou /link? 跳转链接解析为真实 mp.weixin.qq.com 地址"""
        try:
            from curl_cffi import requests as cffi_requests
        except ImportError:
            return

        for article in articles:
            url = article.source_url or ''
            if 'mp.weixin.qq.com' in url:
                continue
            if '/link?' not in url and 'sogou.com' not in url:
                continue
            try:
                full_url = url if url.startswith('http') else f'https://weixin.sogou.com{url}'
                resp = cffi_requests.get(
                    full_url,
                    impersonate='chrome120',
                    timeout=10,
                    allow_redirects=True,
                    headers={'Referer': 'https://weixin.sogou.com/'},
                )
                final_url = str(resp.url)
                if 'mp.weixin.qq.com' in final_url:
                    article.source_url = final_url
                await asyncio.sleep(1.0)
            except Exception:
                pass

    async def _fetch_search_results(self, url: str) -> List[Dict[str, Any]]:
        """获取并解析 Sogou 搜索结果页（用 curl_cffi 绕过 CAPTCHA）"""
        try:
            from curl_cffi import requests as cffi_requests
            resp = cffi_requests.get(url, impersonate='chrome120', timeout=15, headers={
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Referer': 'https://weixin.sogou.com/',
            })
            html = resp.text
            if 'seccodeForm' in html or 'VerifyCode' in html:
                print(f"[SogouWeChat] CAPTCHA 触发，跳过")
                return []
            return self._parse_html(html)
        except ImportError:
            # fallback to urllib
            import urllib.request
            try:
                req = urllib.request.Request(url, headers=self.headers)
                with urllib.request.urlopen(req, timeout=15) as resp:
                    html = resp.read().decode("utf-8", errors="ignore")
                return self._parse_html(html)
            except Exception as e:
                print(f"[SogouWeChat] 请求失败: {e}")
                return []
        except Exception as e:
            print(f"[SogouWeChat] 请求失败: {e}")
            return []

    @staticmethod
    def _decode_sogou_link(href: str) -> str:
        """通过跟随跳转获取真实 mp.weixin.qq.com 地址"""
        if not href:
            return ''
        if 'mp.weixin.qq.com' in href:
            return href
        if '/link?' not in href and 'sogou.com' not in href:
            return ''
        try:
            from curl_cffi import requests as cffi_requests
            full_url = href if href.startswith('http') else f'https://weixin.sogou.com{href}'
            resp = cffi_requests.get(
                full_url,
                impersonate='chrome120',
                timeout=10,
                allow_redirects=True,
                headers={'Referer': 'https://weixin.sogou.com/'},
            )
            final_url = str(resp.url)
            if 'mp.weixin.qq.com' in final_url:
                return final_url
        except Exception:
            pass
        return ''

    def _parse_html(self, html: str) -> List[Dict[str, Any]]:
        """解析搜索结果 HTML，提取文章元数据

        实际 Sogou 微信搜索结果结构：
        <li id="sogou_vr_..._box_N">
          <div class="txt-box">
            <h3><a id="..._title_N">标题（含<em>高亮</em>）</a></h3>
            <p class="txt-info">摘要</p>
            <div class="s-p">
              <span class="all-time-y2">账号名</span>
              <span class="s2"><script>document.write(timeConvert('Unix时间戳'))</script></span>
            </div>
          </div>
        </li>
        """
        articles = []

        # 按 <li> 条目切割
        li_pattern = re.compile(
            r'<li[^>]*id="sogou_vr_[^"]*_box_\d+"[^>]*>(.*?)</li>',
            re.DOTALL
        )

        for li_match in li_pattern.finditer(html):
            block = li_match.group(1)

            # 标题 + 链接：<a id="..._title_N" href="...">
            title_match = re.search(
                r'<a[^>]*id="[^"]*_title_\d+"[^>]*href="([^"]*)"[^>]*>(.*?)</a>',
                block, re.DOTALL
            )
            if not title_match:
                # fallback: href may come before id
                title_match = re.search(
                    r'<a[^>]*href="([^"]*)"[^>]*id="[^"]*_title_\d+"[^>]*>(.*?)</a>',
                    block, re.DOTALL
                )
            if not title_match:
                continue
            article_url = title_match.group(1).strip()
            title = re.sub(r'<[^>]+>', '', title_match.group(2)).strip()
            # 清理 HTML 注释（<!--red_beg--> 等）和实体
            title = re.sub(r'<!--.*?-->', '', title).strip()
            title = html_module.unescape(title)
            if not title:
                continue

            # 摘要：<p class="txt-info">
            abstract_match = re.search(
                r'<p[^>]*class="[^"]*txt-info[^"]*"[^>]*>(.*?)</p>',
                block, re.DOTALL
            )
            abstract = ""
            if abstract_match:
                abstract = re.sub(r'<[^>]+>', '', abstract_match.group(1))
                abstract = re.sub(r'<!--.*?-->', '', abstract).strip()
                abstract = re.sub(r'\s+', ' ', abstract)
                abstract = html_module.unescape(abstract)

            # 账号名：<span class="all-time-y2">
            account_match = re.search(
                r'<span[^>]*class="[^"]*all-time-y2[^"]*"[^>]*>(.*?)</span>',
                block, re.DOTALL
            )
            account = ""
            if account_match:
                account = re.sub(r'<[^>]+>', '', account_match.group(1)).strip()

            # 时间：Unix 时间戳在 timeConvert('...') 中
            time_str = ""
            ts_match = re.search(r"timeConvert\('(\d+)'\)", block)
            if ts_match:
                try:
                    ts = int(ts_match.group(1))
                    time_str = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
                except Exception:
                    pass

            articles.append({
                "title": title,
                "abstract": abstract,
                "account": account,
                "time": time_str,
                "url": article_url,
            })

        return articles

    def _item_to_article(
        self,
        item: Dict[str, Any],
        source_query: str = "",
    ) -> Optional[Article]:
        """将解析结果转换为 Article 对象"""
        try:
            title = item.get("title", "").strip()
            if not title:
                return None

            abstract = item.get("abstract", "").strip()
            account = item.get("account", "").strip()
            time_str = item.get("time", "")

            published_at = _parse_sogou_time(time_str) if time_str else datetime.now()

            # 内容 = 摘要（无法获取全文）
            content = abstract if abstract else title

            # 生成稳定 ID
            id_text = f"{account}:{title}"
            source_id = f"sogou_{hashlib.md5(id_text.encode()).hexdigest()[:12]}"

            # 优先使用解析到的原文链接，回退到 Sogou 搜索链接
            article_url = item.get("url", "").strip()
            if article_url and article_url.startswith("http"):
                source_url = article_url
            else:
                encoded_query = urllib.parse.quote(source_query or title[:20])
                source_url = f"https://weixin.sogou.com/weixin?type=2&query={encoded_query}"

            article = self._create_article(
                source_id=source_id,
                source_url=source_url,
                title=title,
                content=content,
                published_at=published_at,
                content_type=ContentType.ARTICLE,
                author_name=account,
            )

            # 微信公众号行业账号内容相关性高
            article.relevance_score = 0.85
            article.categories = ["industry"]
            if account:
                article.keywords = [account]

            return article

        except Exception as e:
            print(f"[SogouWeChat] 转换文章失败: {e}")
            return None
