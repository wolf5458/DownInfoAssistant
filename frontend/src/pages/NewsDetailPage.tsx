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
  impactDirection?: string;
  impactIntensity?: string;
  qualityScore?: number;
  relevanceScore?: number;
}

function isValidExternalUrl(url?: string): boolean {
  if (!url) return false;
  if (url === '#' || url.startsWith('#')) return false;
  return /^https?:\/\//.test(url);
}

function isTransientLink(url?: string): boolean {
  // sogou 搜索跳转链接是短期凭证，过几小时就失效
  return !!url && url.includes('sogou.com');
}

function extractInlineImages(content: string): string[] {
  if (!content) return [];
  const matches = content.match(/https?:\/\/[^\s)]+\.(?:png|jpg|jpeg|gif|webp)/gi);
  return matches ? Array.from(new Set(matches)).slice(0, 4) : [];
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

  const summaryText = news.summary || news.excerpt || '';
  const fullContent = news.content || '';
  const hasFullContent = fullContent && fullContent.trim().length > summaryText.trim().length;
  const showOriginal = isValidExternalUrl(news.sourceUrl);
  const transient = isTransientLink(news.sourceUrl);
  const inlineImages = extractInlineImages(fullContent);
  const directionClass = news.impactDirection === '利多'
    ? 'bg-up/10 text-up border-up/30'
    : news.impactDirection === '利空'
      ? 'bg-down/10 text-down border-down/30'
      : 'bg-border text-text-secondary border-border';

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

      {/* 新闻主体 */}
      <article className="bg-surface rounded-lg border border-border p-6 md:p-8 shadow-sm">
        {/* 元信息 */}
        <div className="flex flex-wrap items-center gap-2 mb-4">
          <span className="px-2 py-0.5 text-xs font-semibold rounded bg-primary/10 text-primary">
            {news.category}
          </span>
          {news.impactDirection && (
            <span className={`px-2 py-0.5 text-xs font-semibold rounded border ${directionClass}`}>
              {news.impactDirection}{news.impactIntensity ? ` · ${news.impactIntensity}` : ''}
            </span>
          )}
          <span className="text-xs text-text-muted">{news.publishedAt}</span>
          <span className="text-xs text-text-muted">来源：{news.source}</span>
        </div>

        {/* 标题 */}
        <h1 className="font-display text-2xl md:text-3xl text-text mb-4 leading-tight">
          {news.title}
        </h1>

        {/* 第二层：精华摘要 + 查看原文 CTA（悬挂在顶部） */}
        {summaryText && (
          <div className="mb-6 p-4 rounded-lg bg-primary/5 border-l-4 border-primary">
            <div className="text-xs font-semibold text-primary uppercase tracking-wider mb-1.5">摘要</div>
            <p className="text-sm md:text-base text-text-secondary leading-relaxed">
              {summaryText}
            </p>
          </div>
        )}

        {showOriginal && (
          <div className="mb-6 flex items-center justify-between rounded-lg bg-bg border border-border px-4 py-3">
            <div>
              <div className="text-xs text-text-muted mb-0.5">想看完整内容？</div>
              <div className="text-sm text-text-secondary">前往原文链接查看图文详情</div>
              {transient && (
                <div className="text-[11px] text-accent mt-1">
                  注：搜狗微信跳转链接是短期凭证，可能已失效，建议尽快查看
                </div>
              )}
            </div>
            <a
              href={news.sourceUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-primary text-white text-sm font-semibold hover:bg-primary-dark transition-fast btn-press"
            >
              查看原文
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
              </svg>
            </a>
          </div>
        )}

        {/* 第二层正文（图文总结） */}
        <div className="border-t border-border pt-6">
          {hasFullContent ? (
            <div className="space-y-4">
              <div className="text-text-secondary leading-relaxed whitespace-pre-wrap">
                {fullContent}
              </div>
              {inlineImages.length > 0 && (
                <div className="grid grid-cols-2 gap-3 mt-4">
                  {inlineImages.map((src) => (
                    <img
                      key={src}
                      src={src}
                      alt=""
                      loading="lazy"
                      className="w-full h-40 object-cover rounded-md border border-border"
                      onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = 'none'; }}
                    />
                  ))}
                </div>
              )}
            </div>
          ) : (
            <p className="text-sm text-text-muted">
              该新闻仅有摘要可用，{showOriginal ? '请点击上方"查看原文"获取完整内容。' : '暂无原文链接。'}
            </p>
          )}
        </div>

        {/* 标签 */}
        {news.tags && news.tags.length > 0 && (
          <div className="mt-6 pt-6 border-t border-border">
            <div className="flex flex-wrap gap-2">
              {news.tags.map((tag, i) => (
                <span
                  key={i}
                  className="px-2 py-0.5 text-xs rounded-full bg-primary/8 text-primary border border-primary/20"
                >
                  #{tag}
                </span>
              ))}
            </div>
          </div>
        )}

        {/* 底部再来一次 CTA 与质量信息 */}
        <div className="mt-6 pt-6 border-t border-border flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs text-text-muted flex items-center gap-3">
            {typeof news.qualityScore === 'number' && news.qualityScore > 0 && (
              <span>质量 {Math.round(news.qualityScore)}</span>
            )}
            {typeof news.relevanceScore === 'number' && news.relevanceScore > 0 && (
              <span>相关 {Math.round(news.relevanceScore)}</span>
            )}
          </div>
          {showOriginal && (
            <a
              href={news.sourceUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-sm text-primary hover:text-primary-dark font-semibold transition-fast"
            >
              查看原文
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
              </svg>
            </a>
          )}
        </div>
      </article>
    </div>
  );
}
