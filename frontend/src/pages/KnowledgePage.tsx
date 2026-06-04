// 专业知识页面

import { useState, useEffect } from 'react';
import { Chip } from '../components/price';
import { knowledgeApi } from '../services/api';
import { cn } from '../utils';

interface KnowledgeItem {
  id: string;
  title: string;
  content: string;
  category: string;
  tags: string[];
  source?: string;
  updatedAt?: string;
}

// 类别样式 — 统一徽章样式：背景柔和、强对比文字、左侧色条
const categoryStyles: Record<string, string> = {
  '行业标准': 'bg-primary/10 text-primary border-primary/30',
  '标准政策': 'bg-primary/10 text-primary border-primary/30',
  '政策法规': 'bg-up/10 text-up border-up/30',
  '专业知识': 'bg-accent/10 text-accent border-accent/30',
  '技术资料': 'bg-accent/10 text-accent border-accent/30',
  '检测方法': 'bg-neutral/15 text-neutral border-neutral/30',
  '加工工艺': 'bg-primary-dark/10 text-primary-dark border-primary-dark/30',
};

const defaultCategoryStyle = 'bg-border text-text-secondary border-border';

/**
 * 格式化知识内容为段落列表
 */
function formatKnowledgeContent(content: string): string[] {
  if (!content) return [];

  // 先按换行分割
  let paragraphs = content.split(/\n+/).map(p => p.trim()).filter(Boolean);

  // 如果只有一段（没有换行），则按句号分割
  if (paragraphs.length === 1 && paragraphs[0].length > 100) {
    const sentences = paragraphs[0].split(/(?<=[。！？])\s*/);
    paragraphs = [];

    let current = '';
    for (const sentence of sentences) {
      current += sentence;
      // 每2-3个句子组成一段
      if (current.length >= 80 || (current.endsWith('。') && current.length > 50)) {
        paragraphs.push(current);
        current = '';
      }
    }
    if (current) paragraphs.push(current);
  }

  return paragraphs.filter(p => p.length > 0);
}

export function KnowledgePage() {
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<string>('全部');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [knowledge, setKnowledge] = useState<KnowledgeItem[]>([]);
  const [loading, setLoading] = useState(true);

  // 类别从数据动态生成 — 避免硬编码与已沉淀数据不匹配
  const dataCategories = Array.from(new Set(knowledge.map(k => k.category).filter(Boolean)));
  const categories = ['全部', ...dataCategories];

  useEffect(() => {
    async function loadKnowledge() {
      setLoading(true);
      try {
        const items = await knowledgeApi.getList({ limit: 50 });
        setKnowledge(items);
      } catch (error) {
        console.error('加载知识数据失败:', error);
      } finally {
        setLoading(false);
      }
    }
    loadKnowledge();
  }, []);

  const filteredKnowledge = knowledge.filter(item => {
    if (categoryFilter !== '全部' && item.category !== categoryFilter) return false;
    if (searchQuery) {
      const query = searchQuery.toLowerCase();
      return item.title.toLowerCase().includes(query) ||
             item.content.toLowerCase().includes(query) ||
             item.tags.some(tag => tag.toLowerCase().includes(query));
    }
    return true;
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-3xl text-text">专业知识</h1>
          <p className="text-sm text-text-muted mt-1">行业标准、政策法规与技术资料的精选沉淀</p>
        </div>
        <span className="text-sm text-text-muted">
          共 {filteredKnowledge.length} 条知识
        </span>
      </div>

      {/* 搜索和筛选 */}
      <div className="flex flex-wrap gap-4 items-center">
        <div className="flex-1 min-w-[200px]">
          <div className="relative">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="搜索知识..."
              className="w-full px-4 py-2 pl-10 rounded-md border border-border bg-surface text-text text-sm focus:outline-none focus:border-primary"
            />
            <svg className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-text-muted" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <circle cx="11" cy="11" r="8" strokeWidth={2} />
              <line x1="21" y1="21" x2="16.65" y2="16.65" strokeWidth={2} strokeLinecap="round" />
            </svg>
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {categories.map((cat) => (
            <Chip key={cat} label={cat} active={categoryFilter === cat} onClick={() => setCategoryFilter(cat)} />
          ))}
        </div>
      </div>

      {/* 知识列表 */}
      <div className="space-y-4">
        {loading ? (
          [...Array(3)].map((_, i) => (
            <div key={i} className="bg-surface rounded-lg border border-border p-5 overflow-hidden">
              <div className="skeleton h-3 w-16 mb-3 rounded"></div>
              <div className="skeleton h-4 w-full mb-2 rounded"></div>
              <div className="skeleton h-4 w-3/4 mb-3 rounded"></div>
              <div className="skeleton h-3 w-24 rounded"></div>
            </div>
          ))
        ) : filteredKnowledge.map((item) => {
          const catStyle = categoryStyles[item.category] || defaultCategoryStyle;
          const paragraphs = formatKnowledgeContent(item.content);
          const isExpanded = expandedId === item.id;

          return (
            <article
              key={item.id}
              className="bg-surface rounded-lg border border-border shadow-sm overflow-hidden"
            >
              <div
                className="p-5 cursor-pointer hover:bg-primary/4 transition-fast"
                onClick={() => setExpandedId(isExpanded ? null : item.id)}
              >
                <div className="flex items-start justify-between gap-4">
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2 mb-2">
                      <span className={cn(
                        'text-xs font-semibold px-2 py-0.5 rounded-full border',
                        catStyle
                      )}>
                        {item.category}
                      </span>
                      {item.source && (
                        <span className="text-xs text-text-muted">来源：{item.source}</span>
                      )}
                    </div>
                    <h3 className="font-heading text-lg font-bold text-text leading-tight">{item.title}</h3>
                    {item.tags && item.tags.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5 mt-2">
                        {item.tags.map((tag) => (
                          <span
                            key={tag}
                            className="text-xs px-2 py-0.5 rounded-full bg-primary/8 text-primary border border-primary/20"
                          >
                            #{tag}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                  <svg
                    className={`w-5 h-5 text-text-muted transition-transform flex-shrink-0 ${isExpanded ? 'rotate-180' : ''}`}
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <polyline points="6 9 12 15 18 9" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </div>
              </div>

              {/* 展开内容 */}
              {isExpanded && (
                <div className="px-5 pb-5 border-t border-border">
                  <div className="pt-4 space-y-3">
                    {paragraphs.map((para, idx) => (
                      <p key={idx} className="text-sm text-text-secondary leading-relaxed">
                        {para}
                      </p>
                    ))}
                  </div>
                  {item.updatedAt && (
                    <div className="mt-4 text-xs text-text-muted">
                      更新时间：{item.updatedAt}
                    </div>
                  )}
                </div>
              )}
            </article>
          );
        })}
      </div>

      {/* 空状态 */}
      {!loading && filteredKnowledge.length === 0 && (
        <div className="bg-surface rounded-lg border border-border p-8 text-center text-text-muted">
          未找到相关知识
        </div>
      )}
    </div>
  );
}
