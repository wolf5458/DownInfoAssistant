#!/usr/bin/env python3
"""
生产级信息采集脚本

采集羽绒行业信息：
- 行业网站价格和新闻（羽绒金网、中国羽绒信息网）
- 微博热搜和关键词搜索（MediaCrawler）
- 微信公众号/今日头条等新闻内容提取（NewsCrawler）
- AI智能分析和评分
- 自动去重和入库

使用:
    python scripts/collect.py              # 完整采集
    python scripts/collect.py --quick      # 快速采集（跳过AI）
    python scripts/collect.py --news-only  # 只采集新闻（用于URL提取）
"""

import asyncio
import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.storage.repository import SQLiteStorage
from src.storage.models import Article, Platform
from src.collector.relevance_filter import RelevanceFilter
from src.collector.ai_processor import AIEnhancedProcessor
from src.ai.service import AIService

# 行业关键词库
INDUSTRY_KEYWORDS = {
    "primary": [
        "羽绒", "鹅绒", "鸭绒", "down", "feather",
        "羽绒服", "羽绒被", "down jacket", "duvet",
        "羽毛", "水禽", "家禽", "绒子", "蓬松度"
    ],
    "secondary": [
        "保暖", "轻量化", "含绒量", "白鹅绒", "白鸭绒", "灰鹅绒",
        "纺织", "服装", "家纺", "填充"
    ],
    "market": [
        "价格", "行情", "走势", "采购", "供应链",
        "出口", "进口", "产量", "销量"
    ],
    "brands": [
        "波司登", "鸭鸭", "雪中飞", "千仞岗", "艾莱依",
        "柳桥", "华英", "古麒"
    ]
}


class ProductionCollector:
    """生产级采集器 - 多源整合"""

    def __init__(self, use_ai: bool = True):
        self.storage = SQLiteStorage('data/collector.db')
        self.keyword_filter = RelevanceFilter()
        self.ai_processor = AIEnhancedProcessor(use_ai=use_ai)
        self.ai_service = AIService() if use_ai else None
        self.stats = {
            'collected': 0,
            'saved': 0,
            'duplicates': 0,
            'ai_processed': 0,
            'by_source': {},
        }

    async def collect_all(self) -> list:
        """采集所有数据源"""
        all_articles = []

        # 1. 行业网站 - 价格
        print('\n[1] 行业网站价格数据...')
        articles = await self._collect_industry_prices()
        all_articles.extend(articles)
        self._update_stats('industry_price', len(articles))
        print(f'    采集 {len(articles)} 条')

        # 2. 行业网站 - 新闻
        print('\n[2] 行业网站新闻...')
        articles = await self._collect_industry_news()
        all_articles.extend(articles)
        self._update_stats('industry_news', len(articles))
        print(f'    采集 {len(articles)} 条')

        # 3. 微博热搜/关键词搜索（通过 NewsNow API）
        print('\n[3] 微博热搜...')
        articles = await self._collect_weibo_hot()
        all_articles.extend(articles)
        self._update_stats('weibo_hot', len(articles))
        print(f'    采集 {len(articles)} 条')

        # 4. 尝试 MediaCrawler 社交媒体搜索
        print('\n[4] 社交媒体关键词搜索（MediaCrawler）...')
        articles = await self._collect_social_media()
        all_articles.extend(articles)
        self._update_stats('social_media', len(articles))
        print(f'    采集 {len(articles)} 条')

        self.stats['collected'] = len(all_articles)
        return all_articles

    async def collect_news_content(self, urls: list) -> list:
        """
        从URL提取新闻内容（使用NewsCrawler）

        Args:
            urls: 新闻URL列表（支持微信、头条、网易等）

        Returns:
            提取的文章列表
        """
        print(f'\n[NewsCrawler] 提取 {len(urls)} 篇文章...')

        from src.integrations.newscrawler import extract_news

        articles = []
        for url in urls:
            try:
                result = extract_news(url)
                if result:
                    # 转换为Article模型
                    platform_map = {
                        'wechat': Platform.WECHAT,
                        'toutiao': Platform.TOUTIAO,
                        'weibo': Platform.WEIBO,
                        'netease': Platform.RSS,
                        'sohu': Platform.RSS,
                        'tencent': Platform.RSS,
                        'bbc': Platform.RSS,
                        'cnn': Platform.RSS,
                        'twitter': Platform.RSS,
                        'xhs': Platform.XIAOHONGSHU,
                        'zhihu': Platform.ZHIHU,
                        'bilibili': Platform.BILIBILI,
                        'douyin': Platform.DOUYIN,
                    }

                    platform = platform_map.get(result['platform'], Platform.RSS)

                    article = Article(
                        id=result['id'],
                        platform=platform,
                        source_id=result['id'].split(':')[-1] if ':' in result['id'] else '',
                        source_url=result['url'],
                        title=result['title'],
                        content=result['content'],
                        images=result.get('images', []),
                        author=result.get('author', ''),
                        published_at=datetime.fromisoformat(result['published_at']) if result.get('published_at') else datetime.now(),
                        content_hash=str(hash(result['content']) % (10**10)),
                    )
                    articles.append(article)
                    print(f"    提取成功: {result['title'][:30]}...")
            except Exception as e:
                print(f"    提取失败 {url[:50]}: {e}")

        return articles

    async def _collect_industry_prices(self) -> list:
        """采集行业价格数据"""
        import urllib.request
        import json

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

            # 获取标准列表
            std_url = "https://www.cn-down.com/cndown/api/portal/featherStandard/getFeatherStandardList"
            req = urllib.request.Request(std_url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                std_result = json.loads(resp.read().decode('utf-8'))

            if std_result.get('code') != 200:
                return articles

            standards = std_result.get('data', [])
            price_lines = [f"# 羽绒行情日报 - {date}\n"]

            for std in standards[:3]:
                std_id = std.get('id')
                std_name = std.get('name', '')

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
                                for item in items[:5]:
                                    if isinstance(item, dict):
                                        name = item.get('name', '')
                                        price = item.get('price', '')
                                        unit = item.get('unit', '万元/吨')
                                        price_lines.append(f"- {name}: {price} {unit}")

            content = '\n'.join(price_lines)

            article = Article(
                id=f'industry_site:price_{date}',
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

    async def _collect_industry_news(self) -> list:
        """采集行业新闻"""
        import urllib.request
        import re

        articles = []

        # 中国羽绒信息网
        try:
            url = 'https://www.cfd.com.cn'
            req = urllib.request.Request(url, headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            })
            with urllib.request.urlopen(req, timeout=15) as resp:
                html = resp.read().decode('utf-8', errors='ignore')

            news_pattern = r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>([^<]{10,100})</a>'
            matches = re.findall(news_pattern, html)

            # 扩展关键词列表
            all_keywords = (
                INDUSTRY_KEYWORDS['primary'] +
                INDUSTRY_KEYWORDS['secondary'] +
                INDUSTRY_KEYWORDS['market'] +
                INDUSTRY_KEYWORDS['brands']
            )

            for href, title in matches[:30]:
                title = title.strip()
                if any(kw in title for kw in all_keywords):
                    if not href.startswith('http'):
                        href = 'https://www.cfd.com.cn' + href

                    article = Article(
                        id=f'industry_site:cfd_{hash(href) % (10**8)}',
                        platform=Platform.INDUSTRY_SITE,
                        source_id=f'cfd_{hash(href) % (10**8)}',
                        source_url=href,
                        title=title,
                        content=title,
                        published_at=datetime.now(),
                        content_hash=str(hash(title) % (10**10)),
                    )
                    articles.append(article)

            # 去重
            seen = set()
            unique = []
            for a in articles:
                if a.title not in seen:
                    seen.add(a.title)
                    unique.append(a)
            articles = unique[:15]

        except Exception as e:
            print(f'    cfd错误: {e}')

        return articles

    async def _collect_weibo_hot(self) -> list:
        """采集微博热搜（通过NewsNow API）"""
        import urllib.request
        import json

        articles = []

        try:
            url = 'https://newsnow.busiyi.world/api/s?id=weibo'
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode('utf-8'))

            items = data.get('data', {}).get('items', [])

            # 关键词初筛
            all_keywords = (
                INDUSTRY_KEYWORDS['primary'] +
                INDUSTRY_KEYWORDS['secondary'] +
                INDUSTRY_KEYWORDS['market'] +
                INDUSTRY_KEYWORDS['brands']
            )

            for item in items[:50]:
                title = item.get('title', '')
                url = item.get('url', '')

                # 检查是否行业相关
                is_relevant = any(kw in title for kw in all_keywords)

                article = Article(
                    id=f'weibo:hot_{hash(url) % (10**10)}',
                    platform=Platform.WEIBO,
                    source_id=str(hash(url) % (10**8)),
                    source_url=url,
                    title=title,
                    content=title,
                    published_at=datetime.now(),
                    content_hash=str(hash(title) % (10**10)),
                    relevance_score=0.5 if is_relevant else 0.1,  # 行业相关给初始高分
                )
                articles.append(article)

        except Exception as e:
            print(f'    微博热搜错误: {e}')

        return articles

    async def _collect_social_media(self) -> list:
        """采集社交媒体内容（通过MediaCrawler，需要浏览器）"""
        articles = []

        try:
            from src.integrations.mediacrawler import MediaCrawlerIntegration, check_browser_status

            # 检查浏览器状态
            status = check_browser_status()
            if not status['browser_ready']:
                print(f'    浏览器未就绪，跳过社交媒体采集')
                print(f'    启动命令: {status["start_command"]}')
                return articles

            integration = MediaCrawlerIntegration()

            # 搜索行业关键词
            search_keywords = ['羽绒', '羽绒服', '鹅绒', '鸭绒', '羽绒价格']

            results = integration.search('weibo', search_keywords, limit=10)

            for item in results:
                article = Article(
                    id=item['id'],
                    platform=Platform.WEIBO,
                    source_id=item['id'].split(':')[-1] if ':' in item['id'] else '',
                    source_url=item.get('url', ''),
                    title=item.get('title', ''),
                    content=item.get('content', ''),
                    author=item.get('author', ''),
                    published_at=datetime.now(),
                    content_hash=str(hash(item.get('content', '')) % (10**10)),
                )
                articles.append(article)

        except Exception as e:
            print(f'    社交媒体采集错误: {e}')

        return articles

    def _update_stats(self, source: str, count: int):
        """更新统计"""
        if source not in self.stats['by_source']:
            self.stats['by_source'][source] = 0
        self.stats['by_source'][source] += count

    def process_with_ai(self, articles: list) -> tuple:
        """AI处理文章"""
        # 区分行业文章和热榜文章
        industry_articles = []
        hotlist_articles = []

        for a in articles:
            if a.platform == Platform.INDUSTRY_SITE:
                industry_articles.append(a)
            else:
                hotlist_articles.append(a)

        # 热榜文章关键词初筛
        candidates = []
        for a in hotlist_articles:
            if a.relevance_score is None:
                score = self.keyword_filter.score(a)
                a.relevance_score = score
            if a.relevance_score >= 0.1:
                candidates.append(a)

        # 合并
        all_candidates = industry_articles + candidates

        print(f'\n[AI] 行业文章: {len(industry_articles)} 条, 热榜候选: {len(candidates)}/{len(hotlist_articles)} 条')
        print(f'[AI] 待AI处理: {len(all_candidates)} 条')

        # AI精筛
        if self.ai_processor and all_candidates:
            passed, filtered = self.ai_processor.process_batch(all_candidates, min_score=0.3)
            self.stats['ai_processed'] = len(passed)
            print(f'[AI] AI精筛通过: {len(passed)} 条')
            return passed, filtered

        return all_candidates, []

    def save(self, articles: list) -> int:
        """保存到数据库"""
        saved = 0
        for a in articles:
            try:
                if self.storage.save_article(a):
                    saved += 1
                    platform = a.platform.value
                    is_hq = 1 if (a.relevance_score and a.relevance_score >= 0.5) else 0
                    self._update_source_stats(platform, 1, is_hq, a.relevance_score or 0)
                else:
                    self.stats['duplicates'] += 1
            except Exception as e:
                print(f'    保存失败: {e}')
        self.stats['saved'] = saved
        return saved

    def _update_source_stats(self, domain: str, count: int, hq: int, score: float):
        """更新信源统计"""
        from src.collector.source_registry import get_source_registry
        try:
            registry = get_source_registry()
            domain_map = {
                'industry_site': 'cfd.com.cn',
            }
            actual_domain = domain_map.get(domain, domain)
            registry.update_source_stats(actual_domain, count, hq, score)
        except Exception as e:
            pass

    def report(self):
        """输出报告"""
        print('\n' + '=' * 60)
        print('采集报告')
        print('=' * 60)
        print(f'采集总数: {self.stats["collected"]}')
        print(f'AI处理: {self.stats["ai_processed"]}')
        print(f'保存成功: {self.stats["saved"]}')
        print(f'重复跳过: {self.stats["duplicates"]}')

        print(f'\n按来源分布:')
        for source, count in self.stats['by_source'].items():
            print(f'  {source}: {count}')

        # 数据库统计
        stats = self.storage.get_stats()
        print(f'\n数据库总文章: {stats.get("total", 0)}')
        print(f'平台分布: {stats.get("by_platform", {})}')


async def main():
    parser = argparse.ArgumentParser(description='生产级信息采集')
    parser.add_argument('--quick', action='store_true', help='快速模式（跳过AI）')
    parser.add_argument('--schedule', action='store_true', help='定时模式')
    parser.add_argument('--news-only', nargs='+', help='只提取新闻内容（传入URL列表）')
    args = parser.parse_args()

    print('=' * 60)
    print(f'羽绒行业信息采集 - {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    print('=' * 60)

    collector = ProductionCollector(use_ai=not args.quick)

    # 如果只是提取新闻内容
    if args.news_only:
        articles = await collector.collect_news_content(args.news_only)
        print(f'\n提取了 {len(articles)} 篇文章')
        for a in articles:
            print(f"  - {a.title}")
        return

    # 正常采集流程
    articles = await collector.collect_all()

    # AI处理
    if not args.quick:
        passed, filtered = collector.process_with_ai(articles)
        articles_to_save = passed
    else:
        articles_to_save = [a for a in articles if a.relevance_score and a.relevance_score >= 0.3]

    # 保存
    print(f'\n[保存] 保存 {len(articles_to_save)} 条文章...')
    collector.save(articles_to_save)

    # 报告
    collector.report()


if __name__ == '__main__':
    asyncio.run(main())
