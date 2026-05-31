// 行业新闻页面

import { useState, useEffect } from 'react';
import { Chip } from '../components/price';
import { NewsCard } from '../components/news';
import { informationApi, newsApi, type InformationStatus } from '../services/api';

const fallbackCategories = ['全部', '行情价格', '市场分析', '政策标准', '专业知识', '行业动态'];

interface NewsItem {
  id: string;
  category: string;
  title: string;
  excerpt: string;
  source: string;
  publishedAt: string;
  relevanceScore?: number;
  qualityScore?: number;
  impactDirection?: string;
  impactIntensity?: string;
  impactTargets?: string[] | string;
  eventType?: string;
}

interface NewsItemWithDate extends NewsItem {
  date: string;
}

export function NewsPage() {
  const [activeCategory, setActiveCategory] = useState('全部');
  const [news, setNews] = useState<NewsItemWithDate[]>([]);
  const [status, setStatus] = useState<InformationStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setSearchQuery(params.get('q')?.trim() || '');

    async function loadNews() {
      setLoading(true);
      try {
        const freshResult = await newsApi.getList({
          limit: 100,
          maxAgeHours: 48,
          minQuality: 55,
          minRelevance: 45,
        });
        const result = freshResult.items.length > 0
          ? freshResult
          : await newsApi.getList({ limit: 100 });
        const infoStatus = await informationApi.getStatus();
        // 转换 publishedAt 为 date (NewsCard 需要 date 字段)
        const items = result.items.map((n: NewsItem) => ({
          ...n,
          date: n.publishedAt,
        }));
        setNews(items);
        setStatus(infoStatus);
      } catch (error) {
        console.error('加载新闻失败:', error);
      } finally {
        setLoading(false);
      }
    }
    loadNews();
  }, []);

  const filteredNews = news.filter((item) => {
    const categoryMatched = activeCategory === '全部'
      || item.category === activeCategory
      || item.eventType === activeCategory;
    if (!categoryMatched) return false;

    if (!searchQuery) return true;
    const text = `${item.title} ${item.excerpt} ${item.source} ${item.category} ${item.eventType || ''}`.toLowerCase();
    return text.includes(searchQuery.toLowerCase());
  });

  const categories = status?.categories?.length
    ? ['全部', ...status.categories.map((item) => item.category).filter(Boolean)]
    : fallbackCategories;

  const topSources = (status?.freshSources?.length ? status.freshSources : status?.sources)?.slice(0, 4) || [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-3xl text-text">行业信息流</h1>
          <p className="text-sm text-text-muted mt-1">
            按质量、相关性和时效排序，优先展示可影响行情判断的信息
          </p>
        </div>
        <span className="text-sm text-text-muted">共 {filteredNews.length} 条</span>
      </div>

      {status && (
        <section className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="bg-surface border border-border rounded-lg p-4">
            <div className="text-xs text-text-muted">48小时精选</div>
            <div className="text-2xl font-bold text-text mt-1">{status.fresh48hTotal ?? 0}</div>
          </div>
          <div className="bg-surface border border-border rounded-lg p-4">
            <div className="text-xs text-text-muted">有效来源</div>
            <div className="text-2xl font-bold text-text mt-1">{status.sourceCount}</div>
          </div>
          <div className="bg-surface border border-border rounded-lg p-4">
            <div className="text-xs text-text-muted">平均质量</div>
            <div className="text-2xl font-bold text-primary mt-1">{Math.round(status.avgQuality || 0)}</div>
          </div>
          <div className="bg-surface border border-border rounded-lg p-4">
            <div className="text-xs text-text-muted">知识沉淀</div>
            <div className="text-2xl font-bold text-text mt-1">{status.knowledgeTotal}</div>
          </div>
        </section>
      )}

      {topSources.length > 0 && (
        <section className="bg-surface rounded-lg border border-border p-4">
          <div className="text-xs font-semibold text-text-muted mb-3">主要来源</div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2">
            {topSources.map((source) => (
              <div key={source.source} className="rounded-md bg-bg border border-border px-3 py-2">
                <div className="text-sm font-semibold text-text line-clamp-1">{source.source}</div>
                <div className="text-xs text-text-muted mt-1">{source.count} 条 · 质量 {Math.round(source.avgQuality || 0)}</div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* 分类筛选 */}
      <div className="flex flex-wrap gap-2">
        {categories.map((cat) => (
          <Chip
            key={cat}
            label={cat}
            active={activeCategory === cat}
            onClick={() => setActiveCategory(cat)}
          />
        ))}
      </div>

      {searchQuery && (
        <div className="flex items-center justify-between gap-3 bg-primary/5 border border-primary/20 rounded-lg px-4 py-3">
          <div className="text-sm text-text-secondary">
            搜索“<span className="font-semibold text-text">{searchQuery}</span>”，匹配 {filteredNews.length} 条
          </div>
          <button
            onClick={() => {
              setSearchQuery('');
              window.history.replaceState(null, '', '/news');
            }}
            className="px-3 py-1.5 border border-border text-text-secondary rounded-md text-xs font-medium hover:border-primary hover:text-primary transition-fast"
          >
            清除搜索
          </button>
        </div>
      )}

      {/* 新闻列表 */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <div key={i} className="bg-surface rounded-lg border border-border p-5 overflow-hidden">
              <div className="skeleton h-3 w-16 mb-3 rounded"></div>
              <div className="skeleton h-4 w-full mb-2 rounded"></div>
              <div className="skeleton h-4 w-3/4 mb-3 rounded"></div>
              <div className="skeleton h-3 w-24 rounded"></div>
            </div>
          ))}
        </div>
      ) : filteredNews.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {filteredNews.map((news) => (
            <NewsCard key={news.id} {...news} />
          ))}
        </div>
      ) : (
        <div className="p-8 text-center text-text-muted">
          暂无新闻数据
        </div>
      )}
    </div>
  );
}
