"""
多源信息采集器 - 不依赖 MediaCrawler

整合多种数据源：
1. 行业网站：羽绒金网、中国羽绒信息网、唐贸羽绒城
2. 微博关键词搜索：按行业关键词搜索微博（替代热搜榜）
3. 微信公众号：通过 Sogou 微信搜索采集行业公众号文章
"""

import asyncio
import random
import urllib.request
import urllib.parse
import json
import re
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.storage.repository import SQLiteStorage
from src.storage.models import Article, Platform
from src.collector.relevance_filter import RelevanceFilter
from src.adapters.weibo_keyword_adapter import WeiboKeywordAdapter, DOWN_INDUSTRY_KEYWORDS
from src.adapters.sogou_wechat_adapter import SogouWeChatAdapter, DOWN_WECHAT_ACCOUNTS, DOWN_WECHAT_KEYWORDS
from src.adapters.texleader_adapter import TexleaderAdapter
from src.adapters.tnc_adapter import TncAdapter
from src.adapters.cnga_adapter import CngaAdapter
from src.adapters.ccfa_adapter import CcfaAdapter
from src.adapters.cntac_adapter import CntacAdapter
from src.adapters.ctei_adapter import CteiAdapter
from src.adapters.ccct_adapter import CcctAdapter
from src.adapters.sinotex_adapter import SinotexAdapter
from src.adapters.texnet_adapter import TexnetAdapter


# 行业关键词库
INDUSTRY_KEYWORDS = {
    "primary": [
        "羽绒", "鹅绒", "鸭绒", "down", "feather",
        "羽绒服", "羽绒被", "down jacket", "duvet",
        "羽毛", "水禽", "家禽", "绒子", "蓬松度",
        "白鹅绒", "白鸭绒", "灰鹅绒", "灰鸭绒",
    ],
    "secondary": [
        "保暖", "轻量化", "含绒量", "纺织", "服装", "家纺", "填充",
        "聚酯纤维", "锦纶", "尼龙", "防水", "透气",
    ],
    "market": [
        "价格", "行情", "走势", "采购", "供应链",
        "出口", "进口", "产量", "销量", "库存",
    ],
    "brands": [
        "波司登", "鸭鸭", "雪中飞", "千仞岗", "艾莱依",
        "柳桥", "华英", "古麒", "三星羽绒", "光隆",
    ],
}


class MultiSourceCollector:
    """多源信息采集器"""

    def __init__(self):
        self.storage = SQLiteStorage('data/collector.db')
        self.keyword_filter = RelevanceFilter()
        self.all_keywords = (
            INDUSTRY_KEYWORDS['primary'] +
            INDUSTRY_KEYWORDS['secondary'] +
            INDUSTRY_KEYWORDS['market'] +
            INDUSTRY_KEYWORDS['brands']
        )
        self.stats = {'total': 0, 'by_source': {}}

    async def collect_all(self) -> List[Article]:
        """采集所有数据源"""
        all_articles = []

        # 1. 羽绒金网 - 价格数据
        print('\n[1] 羽绒金网价格数据...')
        articles = await self._collect_cn_down_prices()
        all_articles.extend(articles)
        self._update_stats('cn_down_price', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 2. 唐贸羽绒城 - 价格数据
        print('\n[2] 唐贸羽绒城价格数据...')
        articles = await self._collect_downmall_prices()
        all_articles.extend(articles)
        self._update_stats('downmall_price', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 3. 中国羽绒信息网 - 新闻
        print('\n[3] 中国羽绒信息网新闻...')
        articles = await self._collect_cfd_news()
        all_articles.extend(articles)
        self._update_stats('cfd_news', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 4. 微博关键词搜索（行业定向，替代热搜榜）
        print('\n[4] 微博关键词搜索（行业定向）...')
        articles = await self._collect_weibo_keywords()
        all_articles.extend(articles)
        self._update_stats('weibo_keywords', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 5. 微信公众号（Sogou 搜索）
        print('\n[5] 微信公众号文章（Sogou）...')
        articles = await self._collect_wechat_sogou()
        all_articles.extend(articles)
        self._update_stats('wechat_sogou', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 5b. 微信全文提取（NewsCrawler，仅对有真实 URL 的文章）
        wx_articles = [a for a in articles if a.source_url and 'mp.weixin.qq.com' in a.source_url]
        if wx_articles:
            print(f'\n[5b] 微信全文提取（{len(wx_articles)} 篇）...')
            enriched = await self._enrich_wechat_fulltext(wx_articles)
            print(f'    ✓ 成功提取 {enriched}/{len(wx_articles)} 篇全文')

        # 6. 百度新闻搜索（行业关键词）
        print('\n[6] 百度新闻搜索（行业关键词）...')
        articles = await self._collect_baidu_news()
        all_articles.extend(articles)
        self._update_stats('baidu_news', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 7. 纺织导报（texleader.com.cn）
        print('\n[7] 纺织导报行业新闻...')
        articles = await self._collect_texleader_news()
        all_articles.extend(articles)
        self._update_stats('texleader_news', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 8. 全球纺织网（tnc.com.cn）
        print('\n[8] 全球纺织网行业新闻...')
        articles = await self._collect_tnc_news()
        all_articles.extend(articles)
        self._update_stats('tnc_news', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 9. 中国服装协会（cnga.org.cn）
        print('\n[9] 中国服装协会行业新闻...')
        articles = await self._collect_cnga_news()
        all_articles.extend(articles)
        self._update_stats('cnga_news', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 10. 中国化学纤维工业协会（ccfa.com.cn）
        print('\n[10] 中国化纤协会行业新闻...')
        articles = await self._collect_ccfa_news()
        all_articles.extend(articles)
        self._update_stats('ccfa_news', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 11. 中国纺织工业联合会（cntac.org.cn）
        print('\n[11] 中国纺联行业资讯...')
        articles = await self._collect_cntac_news()
        all_articles.extend(articles)
        self._update_stats('cntac_news', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 12. 中国纺织报（ctei.cn）
        print('\n[12] 中国纺织报行业新闻...')
        articles = await self._collect_ctei_news()
        all_articles.extend(articles)
        self._update_stats('ctei_news', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 13. 中国纺织品进出口商会（ccct.org.cn）
        print('\n[13] 中国纺织品进出口商会资讯...')
        articles = await self._collect_ccct_news()
        all_articles.extend(articles)
        self._update_stats('ccct_news', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 14. 锦桥纺织网（sinotex.cn）
        print('\n[14] 锦桥纺织网行业新闻...')
        articles = await self._collect_sinotex_news()
        all_articles.extend(articles)
        self._update_stats('sinotex_news', len(articles))
        print(f'    ✓ {len(articles)} 条')

        # 15. 中国纺织网信息中心（info.texnet.com.cn）
        print('\n[15] 中国纺织网行业新闻...')
        articles = await self._collect_texnet_news()
        all_articles.extend(articles)
        self._update_stats('texnet_news', len(articles))
        print(f'    ✓ {len(articles)} 条')

        self.stats['total'] = len(all_articles)
        return all_articles

    async def _collect_weibo_keywords(self) -> List[Article]:
        """微博关键词搜索 - 行业定向，替代热搜榜"""
        try:
            adapter = WeiboKeywordAdapter()
            articles = await adapter.search_all_keywords(
                keywords=DOWN_INDUSTRY_KEYWORDS,
                limit_per_keyword=8,
            )
            return articles
        except Exception as e:
            print(f'    错误: {e}')
            return []

    async def _collect_wechat_sogou(self) -> List[Article]:
        """微信公众号文章 - 通过 Sogou 搜索采集行业公众号，过滤30天以上旧文章"""
        try:
            adapter = SogouWeChatAdapter()
            articles = await adapter.search_all(
                accounts=DOWN_WECHAT_ACCOUNTS,
                keywords=DOWN_WECHAT_KEYWORDS,
                limit_per_query=5,
            )
            # Sogou 会返回旧缓存文章，过滤掉 60 天以前的
            cutoff = datetime.now() - timedelta(days=60)
            fresh = [a for a in articles if a.published_at and a.published_at >= cutoff]
            if len(fresh) < len(articles):
                print(f'    [时效过滤] {len(articles)} -> {len(fresh)} 条（丢弃 {len(articles)-len(fresh)} 条旧文章）')
            return fresh
        except Exception as e:
            print(f'    错误: {e}')
            return []

    async def _enrich_wechat_fulltext(self, articles: List[Article]) -> int:
        """用 NewsCrawler 提取微信文章全文，直接修改 article.content"""
        try:
            _nc_path = Path(__file__).parent.parent.parent / 'NewsCrawler'
            if str(_nc_path) not in sys.path:
                sys.path.insert(0, str(_nc_path))
            from news_crawler.wechat_news.wechat_news import WeChatNewsCrawler
        except ImportError:
            return 0

        enriched = 0
        loop = asyncio.get_event_loop()
        for article in articles:
            try:
                crawler = WeChatNewsCrawler(article.source_url)
                news_item = await loop.run_in_executor(None, crawler.run)
                if news_item and news_item.texts:
                    full_text = '\n'.join(news_item.texts[:30])
                    if len(full_text) > len(article.content or ''):
                        article.content = full_text
                        article.content_hash = str(hash(full_text) % (10**10))
                        enriched += 1
                await asyncio.sleep(1.5)
            except Exception:
                pass
        return enriched

    async def _collect_baidu_news(self) -> List[Article]:
        """百度新闻搜索 - 行业关键词定向搜索"""
        search_keywords = [
            '羽绒行情', '鹅绒价格', '鸭绒价格',
            '羽绒出口', '羽绒服市场', '羽绒采购',
        ]
        user_agents = [
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15',
        ]
        articles: List[Article] = []
        seen_titles: set = set()
        now = datetime.now()

        for kw in search_keywords:
            try:
                encoded = urllib.parse.quote(kw)
                url = f'https://news.baidu.com/ns?word={encoded}&tn=news&from=news&cl=2&pn=0&rn=20&ct=1'
                req = urllib.request.Request(url, headers={
                    'User-Agent': random.choice(user_agents),
                    'Accept': 'text/html,application/xhtml+xml,*/*',
                    'Accept-Language': 'zh-CN,zh;q=0.9',
                    'Referer': 'https://news.baidu.com/',
                })
                with urllib.request.urlopen(req, timeout=15) as resp:
                    html = resp.read().decode('utf-8', errors='ignore')

                # 提取标题+链接：aria-label="标题：{title}"
                items = re.findall(
                    r'<h3[^>]*class="news-title[^"]*"[^>]*>'
                    r'<a\s+href="([^"]+)"[^>]*aria-label="标题：([^"]+)"',
                    html
                )
                # 提取日期：aria-label="发布于：{date_str}"
                dates = re.findall(r'aria-label="发布于：([^"]+)"', html)
                # 提取摘要：aria-label="摘要 {snippet} 摘要结束"
                snippets = re.findall(r'aria-label="摘要\s+(.*?)\s*摘要结束', html)

                for i, (news_url, title) in enumerate(items):
                    news_url = news_url.replace('&amp;', '&')
                    title = title.strip()

                    if not title or title in seen_titles:
                        continue
                    if not any(kw2 in title for kw2 in self.all_keywords):
                        continue

                    seen_titles.add(title)

                    # 解析日期
                    published_at = now
                    date_str = dates[i] if i < len(dates) else ''
                    if date_str:
                        if '昨天' in date_str:
                            published_at = now - timedelta(days=1)
                        elif '天前' in date_str:
                            m = re.search(r'(\d+)天前', date_str)
                            if m:
                                published_at = now - timedelta(days=int(m.group(1)))
                        elif '小时前' in date_str:
                            published_at = now
                        else:
                            # 尝试从 URL 提取 8 位日期
                            dm = re.search(r'(20\d{2})(\d{2})(\d{2})', news_url)
                            if dm:
                                try:
                                    published_at = datetime(int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
                                except Exception:
                                    pass

                    # 过滤 90 天以上旧文章
                    if (now - published_at).days > 90:
                        continue

                    snippet = snippets[i].strip() if i < len(snippets) else ''
                    content = snippet if len(snippet) > 10 else title

                    article = Article(
                        id=f'industry_site:baidu_news_{hash(news_url) % (10**10)}',
                        platform=Platform.INDUSTRY_SITE,
                        source_id=f'baidu_news_{hash(news_url) % (10**10)}',
                        source_url=news_url,
                        title=title,
                        content=content,
                        published_at=published_at,
                        content_hash=str(hash(content) % (10**10)),
                        relevance_score=0.80,
                        categories=['news', 'industry'],
                        keywords=[kw],
                    )
                    articles.append(article)

                    if len(articles) >= 30:
                        break

                await asyncio.sleep(1.0)

            except Exception as e:
                print(f'    [baidu_news] 关键词"{kw}"失败: {e}')

            if len(articles) >= 30:
                break

        return articles

    async def _collect_texleader_news(self) -> List[Article]:
        """纺织导报新闻 - 行业热点/焦点、行业新闻、市场评述"""
        try:
            adapter = TexleaderAdapter()
            articles = await adapter.fetch_all(
                channels=['channel-62', 'channel-63', 'channel-67'],
                limit_per_channel=8,
            )
            return articles
        except Exception as e:
            print(f'    错误: {e}')
            return []

    async def _collect_tnc_news(self) -> List[Article]:
        """全球纺织网新闻 - 纺城快讯、面料资讯"""
        try:
            adapter = TncAdapter()
            articles = await adapter.fetch_all(
                channels=['/info/c-043001.html', '/info/c-034006.html'],
                limit_per_channel=8,
            )
            return articles
        except Exception as e:
            print(f'    错误: {e}')
            return []

    async def _collect_cnga_news(self) -> List[Article]:
        """中国服装协会新闻 - 行业观察、外贸出口、产业研究、政策解读"""
        try:
            adapter = CngaAdapter()
            articles = await adapter.fetch_all(limit_per_channel=8)
            return articles
        except Exception as e:
            print(f'    错误: {e}')
            return []

    async def _collect_ccfa_news(self) -> List[Article]:
        """中国化纤协会新闻 - 行业要闻、政策法规、行业研究"""
        try:
            adapter = CcfaAdapter()
            articles = await adapter.fetch_all(limit_per_channel=8)
            return articles
        except Exception as e:
            print(f'    错误: {e}')
            return []

    async def _collect_cntac_news(self) -> List[Article]:
        """中国纺联行业资讯 - 行业发展、数据分析、政策法规、国际动态"""
        try:
            adapter = CntacAdapter()
            articles = await adapter.fetch_all(limit_per_channel=8)
            return articles
        except Exception as e:
            print(f'    错误: {e}')
            return []

    async def _collect_ctei_news(self) -> List[Article]:
        """中国纺织报新闻 - 国内资讯、进出口、政策法规、企业新闻"""
        try:
            adapter = CteiAdapter()
            articles = await adapter.fetch_all(limit_per_channel=8)
            return articles
        except Exception as e:
            print(f'    错误: {e}')
            return []

    async def _collect_ccct_news(self) -> List[Article]:
        """中国纺织品进出口商会 - 商会动态、统计分析"""
        try:
            adapter = CcctAdapter()
            articles = await adapter.fetch_all(limit_per_channel=10)
            return articles
        except Exception as e:
            print(f'    错误: {e}')
            return []

    async def _collect_sinotex_news(self) -> List[Article]:
        """锦桥纺织网 - 纺织动态、外贸信息、行业分析、政策法规"""
        try:
            adapter = SinotexAdapter()
            articles = await adapter.fetch_all(limit_per_channel=8)
            return articles
        except Exception as e:
            print(f'    错误: {e}')
            return []

    async def _collect_texnet_news(self) -> List[Article]:
        """中国纺织网信息中心 - 行业新闻、国际资讯、政策法规、企业动态"""
        try:
            adapter = TexnetAdapter()
            articles = await adapter.fetch_all(limit_per_channel=8)
            return articles
        except Exception as e:
            print(f'    错误: {e}')
            return []

    async def _collect_cn_down_prices(self) -> List[Article]:
        """羽绒金网价格数据"""
        articles = []
        try:
            # 获取最新日期
            url = "https://www.cn-down.com/cndown/api/portal/featherPrice/lastDataDate"
            data = json.dumps({}).encode('utf-8')
            headers = {
                'Content-Type': 'application/json; charset=UTF-8',
                'User-Agent': 'Mozilla/5.0',
            }
            req = urllib.request.Request(url, data=data, headers=headers, method='POST')
            with urllib.request.urlopen(req, timeout=15) as resp:
                result = json.loads(resp.read().decode('utf-8'))
                date = result.get('data', '')

            if not date:
                return articles

            # 标准名称映射（API返回的标准名称为空，手动映射）
            standard_names = {
                1: "国标",
                3: "服装标",
                4: "美标",
                5: "欧标",
                6: "日标",
            }

            price_lines = [f"# 羽绒金网行情日报 - {date}\n"]

            # 使用国标数据 (standardId=1)
            for std_id in [1, 3]:  # 国标 + 服装标
                std_name = standard_names.get(std_id, f"标准{std_id}")

                price_url = "https://www.cn-down.com/cndown/api/portal/featherPrice/getFeatherPriceDataList"
                price_data = json.dumps({
                    "standardId": str(std_id),
                    "publishDate": date
                }).encode('utf-8')

                req = urllib.request.Request(price_url, data=price_data, headers=headers, method='POST')
                with urllib.request.urlopen(req, timeout=15) as resp:
                    price_result = json.loads(resp.read().decode('utf-8'))

                if price_result.get('code') == 200 and price_result.get('data'):
                    price_lines.append(f"\n## {std_name}\n")
                    data = price_result['data']

                    if isinstance(data, dict):
                        for category, items in data.items():
                            if isinstance(items, list):
                                price_lines.append(f"\n### {category}\n")
                                for item in items[:6]:  # 每个品类取6个规格
                                    if isinstance(item, dict):
                                        spec = item.get('specification', '')
                                        unit_price = item.get('unitPrice', 0)
                                        fluctuation = item.get('sevenDayFluctuation', 0)
                                        price_lines.append(f"- {category} {spec}%: {unit_price} 元/kg (7日涨跌: {fluctuation}%)")

            content = '\n'.join(price_lines)

            article = Article(
                id=f'industry_site:cn_down_price_{date}',
                platform=Platform.INDUSTRY_SITE,
                source_id=f'cn_down_price_{date}',
                source_url='https://www.cn-down.com/market',
                title=f'羽绒金网行情日报 - {date}',
                content=content,
                published_at=datetime.now(),
                content_hash=str(hash(content) % (10**10)),
                relevance_score=0.95,
                categories=['market', 'price'],
                keywords=['羽绒价格', '行情', '市场'],
            )
            articles.append(article)

        except Exception as e:
            print(f'    错误: {e}')

        return articles

    async def _collect_downmall_prices(self) -> List[Article]:
        """唐贸羽绒城价格数据"""
        articles = []
        try:
            import urllib.parse

            # 白鸭绒价格（type=4, index=0 服装标）
            url = "http://www.downmall.com/index.do?ac=init_price_trend_data"
            post_data = urllib.parse.urlencode({"type": "4", "_index": "0"}).encode("utf-8")
            headers = {
                "User-Agent": "Mozilla/5.0",
                "Content-Type": "application/x-www-form-urlencoded",
            }

            req = urllib.request.Request(url, data=post_data, headers=headers, method='POST')
            with urllib.request.urlopen(req, timeout=15) as resp:
                result = json.loads(resp.read().decode('utf-8'))

            if result.get('code') != 1000:
                return articles

            # 解析数据
            dates = result.get('bjsjList', [])
            price_70 = result.get('ggrpriceList1', [])
            price_80 = result.get('ggrpriceList2', [])
            price_90 = result.get('ggrpriceList3', [])

            if not dates:
                return articles

            # 取最近一天的数据
            latest_date = dates[-1] if dates else ''
            price_lines = [f"# 唐贸羽绒城白鸭绒价格 - {latest_date}\n"]

            if price_70:
                price_lines.append(f"- 70%白鸭绒: {price_70[-1]} 万元/吨")
            if price_80:
                price_lines.append(f"- 80%白鸭绒: {price_80[-1]} 万元/吨")
            if price_90:
                price_lines.append(f"- 90%白鸭绒: {price_90[-1]} 万元/吨")

            # 原料绒价格
            raw_fields = {
                "hnylrpriceList": "湖南原料绒",
                "scylrpriceList": "四川原料绒",
                "tqylrpriceList": "台前原料绒",
                "ggylrpriceList": "贵港原料绒",
            }

            price_lines.append("\n## 原料绒价格\n")
            for field, name in raw_fields.items():
                prices = result.get(field, [])
                if prices and prices[-1]:
                    price_lines.append(f"- {name}: {prices[-1]} 万元/吨")

            content = '\n'.join(price_lines)

            article = Article(
                id=f'industry_site:downmall_{latest_date}',
                platform=Platform.INDUSTRY_SITE,
                source_id=f'downmall_{latest_date}',
                source_url='http://www.downmall.com',
                title=f'唐贸羽绒城行情 - {latest_date}',
                content=content,
                published_at=datetime.now(),
                content_hash=str(hash(content) % (10**10)),
                relevance_score=0.95,
                categories=['market', 'price'],
                keywords=['羽绒价格', '原料绒', '白鸭绒'],
            )
            articles.append(article)

        except Exception as e:
            print(f'    错误: {e}')

        return articles

    async def _collect_cfd_news(self) -> List[Article]:
        """中国羽绒信息网新闻 - 带真实日期和正文"""
        articles = []
        try:
            req = urllib.request.Request('https://www.cfd.com.cn/', headers={
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            })
            with urllib.request.urlopen(req, timeout=15) as resp:
                html = resp.read().decode('utf-8', errors='ignore')

            # 提取新闻条目：title 属性 + 紧跟的日期 div
            pattern = re.compile(
                r'href="(/index\.php\?s=/Web/News/detail/id/(\d+)\.html)"[^>]*title="([^"]+)".*?'
                r'<div class="date">(\d{4}\.\d{2}\.\d{2})</div>',
                re.DOTALL
            )

            seen_ids: set = set()
            for m in pattern.finditer(html):
                path, news_id, title, date_str = m.group(1), m.group(2), m.group(3), m.group(4)
                if news_id in seen_ids:
                    continue
                seen_ids.add(news_id)

                title = title.strip()
                if not title:
                    continue

                try:
                    published_at = datetime.strptime(date_str, '%Y.%m.%d')
                except Exception:
                    published_at = datetime.now()

                url = f'https://www.cfd.com.cn{path}'
                content = await self._fetch_cfd_article(url)
                if not content:
                    content = title

                article = Article(
                    id=f'industry_site:cfd_{news_id}',
                    platform=Platform.INDUSTRY_SITE,
                    source_id=f'cfd_{news_id}',
                    source_url=url,
                    title=title,
                    content=content,
                    published_at=published_at,
                    content_hash=str(hash(content) % (10**10)),
                    relevance_score=0.85,
                    categories=['industry', 'news'],
                    keywords=['羽绒'],
                )
                articles.append(article)

                if len(articles) >= 20:
                    break

                await asyncio.sleep(0.5)

        except Exception as e:
            print(f'    错误: {e}')

        return articles

    async def _fetch_cfd_article(self, url: str) -> str:
        """抓取 cfd.com.cn 文章正文"""
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            })
            with urllib.request.urlopen(req, timeout=10) as resp:
                html = resp.read().decode('utf-8', errors='ignore')

            html = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL)
            html = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.DOTALL)

            paras = re.findall(r'<p[^>]*>(.*?)</p>', html, re.DOTALL)
            texts = []
            nav_noise = {'首页', '登录', '注册', '版权', '备案', 'ENGLISH', '返回旧版'}
            for p in paras:
                text = re.sub(r'<[^>]+>', '', p).strip()
                text = re.sub(r'\s+', ' ', text)
                if len(text) > 15 and not any(n in text for n in nav_noise):
                    texts.append(text)

            return '\n'.join(texts[:15])
        except Exception:
            return ''

    def _update_stats(self, source: str, count: int):
        """更新统计"""
        if source not in self.stats['by_source']:
            self.stats['by_source'][source] = 0
        self.stats['by_source'][source] += count

    def save(self, articles: List[Article]) -> int:
        """保存文章"""
        saved = 0
        for a in articles:
            try:
                if self.storage.save_article(a):
                    saved += 1
            except Exception as e:
                pass
        return saved

    def filter_by_relevance(self, articles: List[Article], min_score: float = 0.2) -> List[Article]:
        """按相关性过滤"""
        return [a for a in articles if a.relevance_score and a.relevance_score >= min_score]

    def report(self):
        """输出报告"""
        print('\n' + '=' * 60)
        print('采集报告')
        print('=' * 60)
        print(f'采集总数: {self.stats["total"]}')

        print(f'\n按来源分布:')
        for source, count in sorted(self.stats['by_source'].items(), key=lambda x: -x[1]):
            print(f'  {source}: {count}')

        # 数据库统计
        stats = self.storage.get_stats()
        print(f'\n数据库总文章: {stats.get("total_articles", stats.get("total", 0))}')
        print(f'平台分布: {stats.get("by_platform", {})}')
        print(f'平均相关性: {stats.get("avg_relevance", 0):.2f}')


async def main():
    print('=' * 60)
    print(f'多源信息采集 - {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    print('=' * 60)

    collector = MultiSourceCollector()

    # 采集
    articles = await collector.collect_all()

    # 过滤
    print(f'\n[过滤] 按相关性筛选...')
    filtered = collector.filter_by_relevance(articles, min_score=0.15)
    print(f'    通过: {len(filtered)}/{len(articles)}')

    # 保存
    print(f'\n[保存] 保存 {len(filtered)} 条文章...')
    saved = collector.save(filtered)
    print(f'    成功: {saved}')

    # 报告
    collector.report()


if __name__ == '__main__':
    asyncio.run(main())
