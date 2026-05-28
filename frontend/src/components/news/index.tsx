// ── 新闻卡片 ──
interface NewsCardProps {
  id?: string;
  category: string;
  title: string;
  excerpt: string;
  source: string;
  date: string;
  url?: string;
  relevanceScore?: number;
  qualityScore?: number;
  impactDirection?: string;
  impactIntensity?: string;
  impactTargets?: string[] | string;
  eventType?: string;
}

function normalizeTargets(targets?: string[] | string): string[] {
  if (!targets) return [];
  if (Array.isArray(targets)) return targets;
  try {
    const parsed = JSON.parse(targets);
    return Array.isArray(parsed) ? parsed : [String(parsed)];
  } catch {
    return [targets];
  }
}

export function NewsCard({
  id,
  category,
  title,
  excerpt,
  source,
  date,
  url,
  relevanceScore,
  qualityScore,
  impactDirection,
  impactIntensity,
  impactTargets,
  eventType,
}: NewsCardProps) {
  const handleClick = () => {
    // 跳转到新闻详情页
    if (id) {
      window.location.href = `/news/${id}`;
    } else if (url && url !== '#' && !url.startsWith('#')) {
      window.open(url, '_blank');
    } else {
      window.location.href = '/news';
    }
  };
  const targets = normalizeTargets(impactTargets).slice(0, 2);
  const directionClass = impactDirection === '利多'
    ? 'bg-up/10 text-up'
    : impactDirection === '利空'
      ? 'bg-down/10 text-down'
      : 'bg-border text-text-secondary';

  return (
    <article
      onClick={handleClick}
      className="bg-surface rounded-lg border border-border p-5 shadow-sm hover:shadow-lg hover:-translate-y-1 transition-normal cursor-pointer card-lift"
    >
      <div className="flex items-center gap-2 mb-2">
        <div className="text-xs font-semibold text-accent">{eventType || category}</div>
        {impactDirection && (
          <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded ${directionClass}`}>
            {impactDirection}{impactIntensity ? ` · ${impactIntensity}` : ''}
          </span>
        )}
      </div>
      <h3 className="font-heading text-base font-bold text-text leading-tight mb-2 line-clamp-2">{title}</h3>
      <p className="text-sm text-text-secondary leading-normal mb-3 line-clamp-3">{excerpt}</p>
      {(qualityScore || relevanceScore || targets.length > 0) && (
        <div className="flex flex-wrap items-center gap-1.5 mb-3">
          {typeof qualityScore === 'number' && qualityScore > 0 && (
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-primary/10 text-primary">质量 {Math.round(qualityScore)}</span>
          )}
          {typeof relevanceScore === 'number' && relevanceScore > 0 && (
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-bg text-text-secondary">相关 {Math.round(relevanceScore)}</span>
          )}
          {targets.map((target) => (
            <span key={target} className="text-[10px] px-1.5 py-0.5 rounded bg-accent/10 text-accent">{target}</span>
          ))}
        </div>
      )}
      <div className="flex items-center justify-between text-xs text-text-muted">
        <span>{date}</span>
        <span>{source}</span>
      </div>
    </article>
  );
}

// ── 新闻列表 ──
interface NewsListProps {
  items: Array<{
    id: string;
    category: string;
    title: string;
    excerpt: string;
    source: string;
    publishedAt: string;
  }>;
}

export function NewsList({ items }: NewsListProps) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
      {items.map((item) => (
        <NewsCard
          key={item.id}
          id={item.id}
          category={item.category}
          title={item.title}
          excerpt={item.excerpt}
          source={item.source}
          date={item.publishedAt}
        />
      ))}
    </div>
  );
}
