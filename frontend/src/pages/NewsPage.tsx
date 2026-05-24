// 行业新闻页面

import { useState, useEffect } from 'react';
import { Chip } from '../components/price';
import { NewsCard } from '../components/news';
import { newsApi } from '../services/api';

const categories = ['全部', '行业动态', '市场分析', '科技前沿', '政策法规', '品牌资讯'];

interface NewsItem {
  id: string;
  category: string;
  title: string;
  excerpt: string;
  source: string;
  publishedAt: string;
}

interface NewsItemWithDate extends NewsItem {
  date: string;
}

export function NewsPage() {
  const [activeCategory, setActiveCategory] = useState('全部');
  const [news, setNews] = useState<NewsItemWithDate[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadNews() {
      setLoading(true);
      try {
        const result = await newsApi.getList({ limit: 100 });
        // 转换 publishedAt 为 date (NewsCard 需要 date 字段)
        const items = result.items.map((n: NewsItem) => ({
          ...n,
          date: n.publishedAt,
        }));
        setNews(items);
      } catch (error) {
        console.error('加载新闻失败:', error);
      } finally {
        setLoading(false);
      }
    }
    loadNews();
  }, []);

  const filteredNews = activeCategory === '全部'
    ? news
    : news.filter(n => n.category === activeCategory);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="font-display text-3xl text-text">行业新闻</h1>
        <span className="text-sm text-text-muted">共 {filteredNews.length} 条</span>
      </div>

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