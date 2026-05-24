// 信息源管理页面

import { useState, useEffect } from 'react';

interface Source {
  id: number;
  name: string;
  url: string;
  category: string;
  quality_score: number;
  relevance_score: number;
  content_count: number;
  status: string;
  last_crawled: string | null;
  created_at: string;
}

export function SourceManagePage() {
  const [sources, setSources] = useState<Source[]>([]);
  const [loading, setLoading] = useState(true);
  const [discoverStatus, setDiscoverStatus] = useState<string | null>(null);
  const [filter, setFilter] = useState<'all' | 'active' | 'pending'>('all');

  useEffect(() => {
    loadSources();
  }, [filter]);

  const loadSources = async () => {
    setLoading(true);
    try {
      const res = await fetch(`/api/admin/sources?status=${filter}`, {
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      const data = await res.json();
      setSources(data.sources || []);
    } catch (e) {
      console.error('加载信息源失败:', e);
    } finally {
      setLoading(false);
    }
  };

  const runDiscovery = async () => {
    setDiscoverStatus('正在启动信息源发现...');
    try {
      const res = await fetch('/api/admin/sources/discover?max_per_seed=5', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      const data = await res.json();
      setDiscoverStatus(data.message);

      // 5秒后刷新列表
      setTimeout(() => {
        loadSources();
        setDiscoverStatus(null);
      }, 5000);
    } catch (e) {
      setDiscoverStatus('启动失败');
    }
  };

  const approveSource = async (id: number) => {
    try {
      await fetch(`/api/admin/sources/${id}/approve`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      loadSources();
    } catch (e) {
      console.error('批准失败:', e);
    }
  };

  const rejectSource = async (id: number) => {
    try {
      await fetch(`/api/admin/sources/${id}/reject`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      loadSources();
    } catch (e) {
      console.error('拒绝失败:', e);
    }
  };

  const deleteSource = async (id: number) => {
    if (!confirm('确定要删除此信息源？')) return;
    try {
      await fetch(`/api/admin/sources/${id}`, {
        method: 'DELETE',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      loadSources();
    } catch (e) {
      console.error('删除失败:', e);
    }
  };

  const statusColors: Record<string, string> = {
    active: 'bg-up/10 text-up',
    pending: 'bg-amber-100 text-amber-700',
    rejected: 'bg-down/10 text-down',
  };

  const statusLabels: Record<string, string> = {
    active: '已启用',
    pending: '待审核',
    rejected: '已拒绝',
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-2xl font-bold text-text">信息源管理</h1>
          <p className="text-sm text-text-muted mt-1">管理和发现羽绒行业信息源</p>
        </div>
        <button
          onClick={runDiscovery}
          className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast"
        >
          发现新信息源
        </button>
      </div>

      {/* 发现状态 */}
      {discoverStatus && (
        <div className="bg-primary/10 border border-primary/20 rounded-lg p-4 text-sm text-primary">
          {discoverStatus}
        </div>
      )}

      {/* 筛选器 */}
      <div className="flex gap-2">
        {(['all', 'active', 'pending'] as const).map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`px-4 py-2 rounded-md text-sm font-medium transition-fast ${
              filter === f
                ? 'bg-primary text-white'
                : 'bg-surface border border-border text-text-secondary hover:border-primary'
            }`}
          >
            {f === 'all' ? '全部' : f === 'active' ? '已启用' : '待审核'}
          </button>
        ))}
      </div>

      {/* 信息源列表 */}
      <div className="bg-surface rounded-lg border border-border">
        {loading ? (
          <div className="p-8 text-center text-text-muted">加载中...</div>
        ) : sources.length === 0 ? (
          <div className="p-8 text-center text-text-muted">暂无信息源</div>
        ) : (
          <div className="divide-y divide-border">
            {sources.map((source) => (
              <div key={source.id} className="p-4 hover:bg-bg/50 transition-fast">
                <div className="flex items-start justify-between gap-4">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className={`px-2 py-0.5 text-xs rounded font-medium ${statusColors[source.status] || 'bg-border text-text-muted'}`}>
                        {statusLabels[source.status] || source.status}
                      </span>
                      <span className="text-xs text-text-muted">{source.category}</span>
                    </div>
                    <h4 className="font-medium text-text truncate">{source.name}</h4>
                    <a
                      href={source.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-sm text-primary hover:underline truncate block"
                    >
                      {source.url}
                    </a>
                    <div className="flex gap-4 mt-2 text-xs text-text-muted">
                      <span>质量: {source.quality_score.toFixed(0)}</span>
                      <span>相关性: {source.relevance_score.toFixed(0)}</span>
                      <span>内容数: {source.content_count}</span>
                    </div>
                  </div>

                  <div className="flex gap-2 flex-shrink-0">
                    {source.status === 'pending' && (
                      <>
                        <button
                          onClick={() => approveSource(source.id)}
                          className="px-3 py-1.5 bg-up text-white rounded text-xs font-medium hover:bg-up/90 transition-fast"
                        >
                          批准
                        </button>
                        <button
                          onClick={() => rejectSource(source.id)}
                          className="px-3 py-1.5 bg-down text-white rounded text-xs font-medium hover:bg-down/90 transition-fast"
                        >
                          拒绝
                        </button>
                      </>
                    )}
                    {source.status === 'active' && (
                      <button
                        onClick={() => rejectSource(source.id)}
                        className="px-3 py-1.5 border border-border text-text-secondary rounded text-xs font-medium hover:border-down hover:text-down transition-fast"
                      >
                        禁用
                      </button>
                    )}
                    {source.status === 'rejected' && (
                      <button
                        onClick={() => approveSource(source.id)}
                        className="px-3 py-1.5 border border-border text-text-secondary rounded text-xs font-medium hover:border-up hover:text-up transition-fast"
                      >
                        启用
                      </button>
                    )}
                    <button
                      onClick={() => deleteSource(source.id)}
                      className="px-3 py-1.5 border border-border text-text-muted rounded text-xs font-medium hover:border-down hover:text-down transition-fast"
                    >
                      删除
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 说明 */}
      <div className="bg-primary/5 rounded-lg border border-primary/20 p-4">
        <div className="flex items-start gap-3">
          <svg className="w-5 h-5 text-primary flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <div>
            <h4 className="font-heading font-semibold text-text mb-1">信息源质量评估</h4>
            <p className="text-sm text-text-secondary">
              系统会自动评估信息源的质量（网站结构、更新频率）和相关性（行业关键词匹配）。
              建议启用质量分≥60且相关性分≥40的信息源。
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
