// ── 新闻卡片 ──
interface NewsCardProps {
  category: string;
  title: string;
  excerpt: string;
  source: string;
  date: string;
}

export function NewsCard({ category, title, excerpt, source, date }: NewsCardProps) {
  return (
    <article className="bg-surface rounded-lg border border-border p-5 shadow-sm hover:shadow-lg hover:-translate-y-1 transition-normal cursor-pointer card-lift">
      <div className="text-xs font-semibold text-accent uppercase tracking-wider mb-2">{category}</div>
      <h3 className="font-heading text-base font-bold text-text leading-tight mb-2 line-clamp-2">{title}</h3>
      <p className="text-sm text-text-secondary leading-normal mb-3 line-clamp-3">{excerpt}</p>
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
