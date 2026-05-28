// 新闻详情页面

import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';

interface NewsDetail {
  id: string;
  title: string;
  content: string;
  summary?: string;
  excerpt?: string;
  category: string;
  source: string;
  sourceUrl: string;
  publishedAt: string;
  tags: string[];
}

export function NewsDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [news, setNews] = useState<NewsDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadNews() {
      if (!id) return;
      setLoading(true);
      try {
        const res = await fetch(`/api/news/${id}`);
        if (!res.ok) throw new Error('新闻不存在');
        const data = await res.json();
        setNews(data);
      } catch (e) {
        setError(e instanceof Error ? e.message : '加载失败');
      } finally {
        setLoading(false);
      }
    }
    loadNews();
  }, [id]);

  if (loading) {
    return (
      <div className="max-w-3xl mx-auto space-y-6">
        <div className="skeleton h-8 w-3/4 rounded"></div>
        <div className="skeleton h-4 w-32 rounded"></div>
        <div className="skeleton h-64 w-full rounded"></div>
      </div>
    );
  }

  if (error || !news) {
    return (
      <div className="max-w-3xl mx-auto text-center py-12">
        <p className="text-down mb-4">{error || '新闻不存在'}</p>
        <button
          onClick={() => navigate('/news')}
          className="px-4 py-2 bg-primary text-white rounded-md hover:bg-primary-dark transition-fast"
        >
          返回新闻列表
        </button>
      </div>
    );
  }

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      {/* 返回按钮 */}
      <button
        onClick={() => navigate('/news')}
        className="inline-flex items-center gap-1 text-sm text-text-muted hover:text-primary transition-fast"
      >
        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
        </svg>
        返回新闻列表
      </button>

      {/* 新闻标题 */}
      <article className="bg-surface rounded-lg border border-border p-6 md:p-8 shadow-sm">
        <div className="flex items-center gap-2 mb-4">
          <span className="px-2 py-0.5 text-xs font-medium rounded bg-primary/10 text-primary">
            {news.category}
          </span>
          <span className="text-xs text-text-muted">{news.publishedAt}</span>
        </div>

        <h1 className="font-display text-2xl md:text-3xl text-text mb-4 leading-tight">
          {news.title}
        </h1>

        <div className="flex items-center gap-4 text-sm text-text-muted mb-6 pb-6 border-b border-border">
          <span>来源：{news.source}</span>
        </div>

        {/* 新闻内容 */}
        <div className="prose prose-neutral max-w-none">
          {news.content ? (
            <div className="text-text-secondary leading-relaxed whitespace-pre-wrap">
              {news.content}
            </div>
          ) : (
            <div className="text-text-secondary leading-relaxed">
              {news.summary ?? news.excerpt}
              <p className="mt-4 text-text-muted text-sm">
                * 该新闻暂无详细内容，以上为摘要。
              </p>
            </div>
          )}
        </div>

        {/* 标签 */}
        {news.tags && news.tags.length > 0 && (
          <div className="mt-6 pt-6 border-t border-border">
            <div className="flex flex-wrap gap-2">
              {news.tags.map((tag, i) => (
                <span
                  key={i}
                  className="px-2 py-0.5 text-xs rounded-full bg-border text-text-secondary"
                >
                  {tag}
                </span>
              ))}
            </div>
          </div>
        )}

        {/* 原文链接 */}
        {news.sourceUrl && news.sourceUrl !== '#' && !news.sourceUrl.startsWith('#') && !news.sourceUrl.includes('sogou.com') && (
          <div className="mt-6 pt-6 border-t border-border">
            <a
              href={news.sourceUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-sm text-primary hover:text-primary-dark transition-fast"
            >
              查看原文
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
              </svg>
            </a>
          </div>
        )}
      </article>
    </div>
  );
}
