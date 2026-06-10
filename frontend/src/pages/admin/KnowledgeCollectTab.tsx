// 知识采集Tab - AI转化机制说明、知识转化列表、知识库管理

import { useEffect, useState } from 'react';
import { cn } from '../../utils';

interface KnowledgeItem {
  id: number;
  title: string;
  content: string;
  category: string;
  tags: string[];
  source: string;
  source_url: string;
  updated_at: string;
  created_at: string;
}

interface PendingKnowledge {
  id: number;
  title: string;
  content: string;
  category: string;
  relevanceScore?: number;
  source: string;
  created_at: string;
}

function handleUnauthorized(res: Response) {
  if (res.status !== 401) return false;
  localStorage.removeItem('admin_token');
  localStorage.removeItem('admin_token_expiry');
  window.location.reload();
  return true;
}

export function KnowledgeCollectTab() {
  const [confirmedKnowledge, setConfirmedKnowledge] = useState<KnowledgeItem[]>([]);
  const [pendingKnowledge, setPendingKnowledge] = useState<PendingKnowledge[]>([]);
  const [loading, setLoading] = useState(true);
  const [mechanismExpanded, setMechanismExpanded] = useState(false);
  const [categoryFilter, setCategoryFilter] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [actionSubmitting, setActionSubmitting] = useState<number | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editForm, setEditForm] = useState<Partial<KnowledgeItem>>({});

  const token = localStorage.getItem('admin_token') || '';

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      // 加载已入库知识
      const knowledgeRes = await fetch('/api/admin/knowledge', {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (handleUnauthorized(knowledgeRes)) return;
      if (knowledgeRes.ok) {
        const data = await knowledgeRes.json();
        setConfirmedKnowledge(Array.isArray(data) ? data : []);
      }
    } catch (e) {
      console.error('加载知识数据失败:', e);
    } finally {
      setLoading(false);
    }
  };

  const handleConfirm = async (item: PendingKnowledge) => {
    setActionSubmitting(item.id);
    try {
      await fetch('/api/admin/feedback', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          feedbackType: 'positive',
          targetType: 'knowledge',
          targetId: item.id,
          reason: '人工确认入库',
        }),
      });
      setPendingKnowledge((prev) => prev.filter((k) => k.id !== item.id));
    } catch { /* ignore */ }
    finally {
      setActionSubmitting(null);
    }
  };

  const handleReject = async (item: PendingKnowledge) => {
    setActionSubmitting(item.id);
    try {
      await fetch('/api/admin/feedback', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          feedbackType: 'negative',
          targetType: 'knowledge',
          targetId: item.id,
          reason: '人工拒绝入库',
        }),
      });
      setPendingKnowledge((prev) => prev.filter((k) => k.id !== item.id));
    } catch { /* ignore */ }
    finally {
      setActionSubmitting(null);
    }
  };

  const handleEditSubmit = async (id: number) => {
    try {
      const res = await fetch(`/api/admin/knowledge/${id}`, {
        method: 'PUT',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(editForm),
      });
      if (handleUnauthorized(res)) return;
      if (res.ok) {
        setEditingId(null);
        loadData();
      }
    } catch { /* ignore */ }
  };

  const handleDeleteConfirmed = async (id: number) => {
    if (!confirm('确定删除该知识条目？')) return;
    try {
      const res = await fetch(`/api/admin/knowledge/${id}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` },
      });
      if (handleUnauthorized(res)) return;
      if (res.ok) {
        setConfirmedKnowledge((prev) => prev.filter((k) => k.id !== id));
      }
    } catch { /* ignore */ }
  };

  const filteredKnowledge = confirmedKnowledge.filter((item) => {
    if (categoryFilter && item.category !== categoryFilter) return false;
    if (
      searchQuery &&
      !item.title.toLowerCase().includes(searchQuery.toLowerCase())
    )
      return false;
    return true;
  });

  const categories = [...new Set(confirmedKnowledge.map((k) => k.category).filter(Boolean))];

  if (loading) {
    return <div className="text-text-muted text-sm py-8 text-center">加载中...</div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="font-heading font-semibold text-text text-lg mb-1">知识采集</h2>
        <p className="text-sm text-text-muted">
          管理AI自动转化和人工确认的知识条目
        </p>
      </div>

      {/* AI转化机制说明卡片 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <button
          onClick={() => setMechanismExpanded(!mechanismExpanded)}
          className="w-full flex items-center justify-between"
        >
          <h3 className="font-heading font-semibold text-text">
            AI转化机制说明
          </h3>
          <svg
            className={cn(
              'w-5 h-5 text-text-muted transition-transform',
              mechanismExpanded && 'rotate-180'
            )}
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M19 9l-7 7-7-7"
            />
          </svg>
        </button>
        {mechanismExpanded && (
          <div className="mt-4 text-sm text-text-secondary space-y-2">
            <p>
              <span className="font-medium text-text">自动转化：</span>
              系统从信息采集流中自动识别行业知识内容，通过AI分析其相关性、权威性和完整性。
            </p>
            <p>
              <span className="font-medium text-text">入库标准：</span>
              相关性评分 &gt; 70% 的内容将自动入库；50%-70% 的内容进入待确认列表，需人工审核。
            </p>
            <p>
              <span className="font-medium text-text">分类规则：</span>
              AI根据内容自动分配分类标签（标准、技术、政策、科普等），管理员可手动调整。
            </p>
            <p>
              <span className="font-medium text-text">转化阈值：</span>
              可在
              <a
                href="/admin/settings?section=knowledge"
                className="text-primary hover:underline mx-1"
              >
                设置页-知识采集设置
              </a>
              中调整自动入库的相关性阈值。
            </p>
          </div>
        )}
      </div>

      {/* 知识库管理 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h3 className="font-heading font-semibold text-text mb-4">
          知识库管理
          <span className="text-xs text-text-muted ml-2 font-normal">
            ({confirmedKnowledge.length} 条已入库)
          </span>
        </h3>

        {/* 筛选和搜索 */}
        <div className="flex flex-wrap items-center gap-3 mb-4">
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="px-3 py-1.5 rounded-md border border-border bg-surface text-xs text-text focus:outline-none focus:border-primary"
          >
            <option value="">全部分类</option>
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="搜索知识条目..."
            className="px-3 py-1.5 rounded-md border border-border bg-surface text-xs text-text focus:outline-none focus:border-primary flex-1 min-w-48"
          />
        </div>

        {filteredKnowledge.length === 0 ? (
          <p className="text-sm text-text-muted py-4 text-center">
            {confirmedKnowledge.length === 0
              ? '暂无已入库知识条目'
              : '无匹配条目'}
          </p>
        ) : (
          <div className="border border-border rounded-lg overflow-hidden">
            <div className="grid grid-cols-[1fr_100px_120px_100px] gap-3 px-3 py-2 bg-bg text-xs font-semibold text-text-muted">
              <span>标题</span>
              <span className="text-center">分类</span>
              <span className="text-center">更新时间</span>
              <span className="text-center">操作</span>
            </div>
            {filteredKnowledge.map((item) => (
              <div
                key={item.id}
                className="grid grid-cols-[1fr_100px_120px_100px] gap-3 px-3 py-2 border-t border-border text-xs items-center"
              >
                {editingId === item.id ? (
                  <>
                    <input
                      value={editForm.title || item.title}
                      onChange={(e) =>
                        setEditForm({ ...editForm, title: e.target.value })
                      }
                      className="px-2 py-1 rounded border border-border bg-surface text-text text-xs focus:outline-none focus:border-primary"
                    />
                    <select
                      value={editForm.category || item.category}
                      onChange={(e) =>
                        setEditForm({ ...editForm, category: e.target.value })
                      }
                      className="px-2 py-1 rounded border border-border bg-surface text-xs focus:outline-none focus:border-primary"
                    >
                      {categories.map((cat) => (
                        <option key={cat} value={cat}>
                          {cat}
                        </option>
                      ))}
                    </select>
                    <span className="text-center text-text-muted">
                      {item.updated_at}
                    </span>
                    <span className="flex justify-center gap-1">
                      <button
                        onClick={() => handleEditSubmit(item.id)}
                        className="text-xs text-up hover:underline"
                      >
                        保存
                      </button>
                      <button
                        onClick={() => setEditingId(null)}
                        className="text-xs text-text-muted hover:underline"
                      >
                        取消
                      </button>
                    </span>
                  </>
                ) : (
                  <>
                    <span className="text-text truncate" title={item.title}>
                      {item.title}
                    </span>
                    <span className="text-center text-text-muted">
                      {item.category || '-'}
                    </span>
                    <span className="text-center text-text-muted">
                      {item.updated_at}
                    </span>
                    <span className="flex justify-center gap-1">
                      <button
                        onClick={() => {
                          setEditingId(item.id);
                          setEditForm({
                            title: item.title,
                            category: item.category,
                          });
                        }}
                        className="text-xs text-primary hover:underline"
                      >
                        编辑
                      </button>
                      <button
                        onClick={() => handleDeleteConfirmed(item.id)}
                        className="text-xs text-down hover:underline"
                      >
                        删除
                      </button>
                    </span>
                  </>
                )}
              </div>
            ))}
          </div>
        )}

        {/* 跳转设置 */}
        <div className="mt-4 pt-3 border-t border-border">
          <a
            href="/admin/settings?section=knowledge"
            className="text-xs text-primary hover:underline"
          >
            调整转化阈值 →
          </a>
        </div>
      </div>
    </div>
  );
}
