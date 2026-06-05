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
  source_type?: string;
  collect_method?: string;
  authority?: number;
  notes?: string;
  success_count?: number;
  failure_count?: number;
  last_error?: string | null;
  last_success_at?: string | null;
  disabled_reason?: string | null;
  discovery_task?: {
    id: number;
    status: string;
    attempts: number;
    last_error?: string | null;
    article_id?: number | null;
    updated_at?: string;
  } | null;
  last_crawled: string | null;
  created_at: string;
}

interface AdminTask {
  id: string;
  taskType: string;
  label: string;
  status: 'queued' | 'running' | 'success' | 'degraded' | 'failed';
  progress: number;
  message: string;
  startedAt: string;
  finishedAt?: string | null;
  error?: string | null;
}

export function SourceManagePage() {
  const [sources, setSources] = useState<Source[]>([]);
  const [loading, setLoading] = useState(true);
  const [discoverStatus, setDiscoverStatus] = useState<string | null>(null);
  const [actionStatus, setActionStatus] = useState<string | null>(null);
  const [busySourceIds, setBusySourceIds] = useState<Set<number>>(new Set());
  const [filter, setFilter] = useState<'attention' | 'all' | 'active' | 'pending'>('attention');
  const [typeFilter, setTypeFilter] = useState<'all' | 'web' | 'wechat'>('all');
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [maintenanceTask, setMaintenanceTask] = useState<AdminTask | null>(null);

  useEffect(() => {
    loadSources();
  }, [filter]);

  useEffect(() => {
    loadAdminTasks();
  }, []);

  useEffect(() => {
    if (!maintenanceTask || !['queued', 'running'].includes(maintenanceTask.status)) return;
    const timer = window.setInterval(() => {
      loadAdminTasks();
      loadSources(false);
    }, 2500);
    return () => window.clearInterval(timer);
  }, [maintenanceTask]);

  const loadSources = async (showLoading = true) => {
    if (showLoading) setLoading(true);
    try {
      const apiStatus = filter === 'attention' ? 'all' : filter;
      const res = await fetch(`/api/admin/sources?status=${apiStatus}`, {
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      if (res.status === 401) {
        localStorage.removeItem('admin_token');
        localStorage.removeItem('admin_token_expiry');
        window.location.reload();
        return;
      }
      const data = await res.json();
      setSources(data.sources || []);
    } catch (e) {
      console.error('加载信息源失败:', e);
    } finally {
      if (showLoading) setLoading(false);
    }
  };

  const handleUnauthorized = (res: Response) => {
    if (res.status !== 401) return false;
    localStorage.removeItem('admin_token');
    localStorage.removeItem('admin_token_expiry');
    window.location.reload();
    return true;
  };

  const runDiscovery = async () => {
    setDiscoverStatus('高级操作：正在启动候选源发现。完成后新源会出现在“需要处理”。');
    try {
      const res = await fetch('/api/admin/sources/discover?max_per_seed=5', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      setDiscoverStatus(data.message || '信息源发现任务已完成');

      // 5秒后刷新列表
      setTimeout(() => {
        loadSources();
        setDiscoverStatus(null);
      }, 5000);
    } catch {
      setDiscoverStatus('启动失败');
    }
  };

  const seedCuratedSources = async () => {
    setDiscoverStatus('高级操作：正在补齐内置精选源。已有源不会重复写入。');
    try {
      const res = await fetch('/api/admin/sources/seed-curated', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      setDiscoverStatus(data.message || '精选源写入完成');
      loadSources();
      setTimeout(() => setDiscoverStatus(null), 4000);
    } catch {
      setDiscoverStatus('写入精选源失败');
    }
  };

  const loadAdminTasks = async () => {
    try {
      const res = await fetch('/api/admin/tasks?limit=10', {
        headers: { 'Authorization': `Bearer ${localStorage.getItem('admin_token')}` },
      });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      const task = (data.tasks || []).find((item: AdminTask) => item.taskType === 'source_maintenance');
      if (task) setMaintenanceTask(task);
    } catch {
      // 任务状态只用于辅助展示，失败时不阻断主列表。
    }
  };

  const runSourceMaintenance = async () => {
    setDiscoverStatus(null);
    setActionStatus(null);
    try {
      const res = await fetch('/api/admin/tasks', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ taskType: 'source_maintenance', limit: 2 }),
      });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || '自动维护启动失败');
      setMaintenanceTask(data);
      setActionStatus(`自动维护已启动：${data.id}。系统会补齐基础源、发现候选源、刷新质量分并暂停低质量源。`);
    } catch (e) {
      setActionStatus(e instanceof Error ? e.message : '自动维护启动失败');
    }
  };

  const approveSource = async (id: number) => {
    setBusySourceIds((prev) => new Set(prev).add(id));
    setActionStatus('正在启用信息源...');
    try {
      const res = await fetch(`/api/admin/sources/${id}/approve`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      if (handleUnauthorized(res)) return;
      if (!res.ok) throw new Error('启用失败');
      setActionStatus('信息源已启用');
      loadSources();
    } catch (e) {
      setActionStatus(e instanceof Error ? e.message : '启用失败');
    } finally {
      setBusySourceIds((prev) => {
        const next = new Set(prev);
        next.delete(id);
        return next;
      });
      setTimeout(() => setActionStatus(null), 3000);
    }
  };

  const rejectSource = async (id: number) => {
    setBusySourceIds((prev) => new Set(prev).add(id));
    setActionStatus('正在禁用信息源...');
    try {
      const res = await fetch(`/api/admin/sources/${id}/reject`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      if (handleUnauthorized(res)) return;
      if (!res.ok) throw new Error('禁用失败');
      setActionStatus('信息源已禁用');
      loadSources();
    } catch (e) {
      setActionStatus(e instanceof Error ? e.message : '禁用失败');
    } finally {
      setBusySourceIds((prev) => {
        const next = new Set(prev);
        next.delete(id);
        return next;
      });
      setTimeout(() => setActionStatus(null), 3000);
    }
  };

  const enqueueSourceTask = async (source: Source) => {
    setBusySourceIds((prev) => new Set(prev).add(source.id));
    setActionStatus(`正在把「${source.name}」标记为待接入公众号源...`);
    try {
      const res = await fetch(`/api/admin/wechat/source-tasks/${source.id}`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      if (handleUnauthorized(res)) return;
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || '标记待接入失败');
      }
      const data = await res.json();
      setActionStatus(
        `「${data.sourceName || source.name}」已进入待接入列表：新增 ${data.inserted || 0}，重新激活 ${data.reactivated || 0}，已存在 ${data.skipped || 0}。下一步可到“接入微信文章”粘贴文章链接。`
      );
      loadSources();
    } catch (e) {
      setActionStatus(e instanceof Error ? e.message : '标记待接入失败');
    } finally {
      setBusySourceIds((prev) => {
        const next = new Set(prev);
        next.delete(source.id);
        return next;
      });
      setTimeout(() => setActionStatus(null), 5000);
    }
  };

  const deleteSource = async (id: number) => {
    if (!confirm('确定要删除此信息源？')) return;
    setBusySourceIds((prev) => new Set(prev).add(id));
    setActionStatus('正在删除信息源...');
    try {
      const res = await fetch(`/api/admin/sources/${id}`, {
        method: 'DELETE',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      if (handleUnauthorized(res)) return;
      if (!res.ok) throw new Error('删除失败');
      setActionStatus('信息源已删除');
      loadSources();
    } catch (e) {
      setActionStatus(e instanceof Error ? e.message : '删除失败');
    } finally {
      setBusySourceIds((prev) => {
        const next = new Set(prev);
        next.delete(id);
        return next;
      });
      setTimeout(() => setActionStatus(null), 3000);
    }
  };

  const batchAction = async (action: 'approve' | 'reject' | 'delete') => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;
    const label = action === 'approve' ? '启用' : action === 'reject' ? '禁用' : '删除';
    if (action === 'delete' && !confirm(`确定要批量${label}选中的 ${ids.length} 条信息源？`)) return;
    setActionStatus(`正在批量${label}...`);
    try {
      const res = await fetch('/api/admin/sources/batch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${localStorage.getItem('admin_token')}` },
        body: JSON.stringify({ action, ids }),
      });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `${label}失败`);
      setActionStatus(`批量${label}完成：成功 ${data.success}，失败 ${data.failed}`);
      setSelectedIds(new Set());
      loadSources();
    } catch (e) {
      setActionStatus(e instanceof Error ? e.message : `${label}失败`);
    }
    setTimeout(() => setActionStatus(null), 4000);
  };

  const toggleSelect = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const toggleSelectAll = () => {
    if (selectedIds.size === visibleSources.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(visibleSources.map((s) => s.id)));
    }
  };

  const statusColors: Record<string, string> = {
    active: 'bg-up/10 text-up',
    pending: 'bg-amber-100 text-amber-700',
    paused: 'bg-border text-text-muted',
    rejected: 'bg-down/10 text-down',
  };

  const statusLabels: Record<string, string> = {
    active: '已启用',
    pending: '待审核',
    paused: '已暂停',
    rejected: '已拒绝',
  };

  const collectMethodLabels: Record<string, string> = {
    html: '网页抓取',
    rss: 'RSS',
    api: '接口',
    manual_url: '公众号 URL/发现',
    sogou_search: '公开搜索',
    derived: '反向沉淀',
  };

  const taskStatusLabels: Record<string, string> = {
    pending: '待处理',
    running: '处理中',
    done: '已完成',
    failed: '失败',
    needs_url: '需补 URL',
  };

  const sourceNeedsAttention = (source: Source) => {
    const taskStatus = source.discovery_task?.status;
    return source.status === 'pending'
      || source.status === 'paused'
      || taskStatus === 'failed'
      || taskStatus === 'needs_url'
      || (source.source_type === 'wechat' && source.status === 'active' && (source.content_count || 0) === 0 && !taskStatus)
      || (source.failure_count || 0) >= 3;
  };

  const typedSources = typeFilter === 'all'
    ? sources
    : sources.filter((source) => source.source_type === typeFilter);

  const visibleSources = filter === 'attention'
    ? typedSources.filter(sourceNeedsAttention)
    : typedSources;

  const sourceStats = sources.reduce(
    (acc, source) => {
      acc.total += 1;
      if (source.source_type === 'wechat') acc.wechat += 1;
      if (source.source_type === 'web') acc.web += 1;
      if (source.status === 'active') acc.active += 1;
      if (source.status === 'pending') acc.pending += 1;
      if (source.status === 'paused') acc.paused += 1;
      if (sourceNeedsAttention(source)) acc.attention += 1;
      return acc;
    },
    { total: 0, web: 0, wechat: 0, active: 0, pending: 0, paused: 0, attention: 0 }
  );

  const taskIsRunning = maintenanceTask && ['queued', 'running'].includes(maintenanceTask.status);
  const taskTone = maintenanceTask?.status === 'failed'
    ? 'bg-down/10 border-down/20 text-down'
    : maintenanceTask?.status === 'success'
      ? 'bg-up/10 border-up/20 text-up'
      : 'bg-primary/10 border-primary/20 text-primary';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-text">信息源管理</h1>
          <p className="text-sm text-text-muted mt-1">系统自动维护为主，人工只处理异常源和新候选源</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={runSourceMaintenance}
            disabled={!!taskIsRunning}
            className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50"
          >
            {taskIsRunning ? '自动维护中...' : '运行自动维护'}
          </button>
          <a
            href="/admin/collect"
            className="px-4 py-2 border border-border text-text-secondary rounded-md text-sm font-medium hover:border-primary hover:text-primary transition-fast"
          >
            查看采集任务
          </a>
        </div>
      </div>

      <section className="bg-surface rounded-lg border border-border p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <h2 className="font-heading font-semibold text-text">自动维护做什么</h2>
            <p className="text-sm text-text-secondary mt-1">
              一次运行会补齐内置高质量源、从种子源发现候选源、刷新质量和内容数，并自动暂停长期无效或低质量源。
              正常情况下你只需要看“需要处理”，不需要逐个管理全部源。
            </p>
          </div>
          <button
            onClick={() => setShowAdvanced(!showAdvanced)}
            className="px-3 py-2 border border-border text-text-secondary rounded-md text-sm hover:border-primary hover:text-primary transition-fast"
          >
            {showAdvanced ? '收起高级操作' : '高级操作'}
          </button>
        </div>

        {maintenanceTask && (
          <div className={`mt-4 rounded-lg border p-4 text-sm ${taskTone}`}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="font-medium">{maintenanceTask.message || '自动维护任务已创建'}</span>
              <span>{maintenanceTask.progress || 0}%</span>
            </div>
            <div className="mt-3 h-2 rounded-full bg-surface overflow-hidden">
              <div
                className={`h-full rounded-full ${maintenanceTask.status === 'failed' ? 'bg-down' : maintenanceTask.status === 'success' ? 'bg-up' : 'bg-primary'}`}
                style={{ width: `${Math.max(4, maintenanceTask.progress || 0)}%` }}
              />
            </div>
          </div>
        )}

        {showAdvanced && (
          <div className="mt-4 rounded-lg border border-border bg-bg p-4">
            <div className="text-sm font-medium text-text mb-2">高级操作只在排障或初始化时使用</div>
            <div className="flex flex-wrap gap-2">
              <button
                onClick={seedCuratedSources}
                className="px-3 py-2 bg-surface border border-border text-text-secondary rounded-md text-sm font-medium hover:border-primary hover:text-primary transition-fast"
              >
                仅补齐精选源
              </button>
              <button
                onClick={runDiscovery}
                className="px-3 py-2 bg-surface border border-border text-text-secondary rounded-md text-sm font-medium hover:border-primary hover:text-primary transition-fast"
              >
                仅发现候选源
              </button>
            </div>
          </div>
        )}
      </section>

      {(discoverStatus || actionStatus) && (
        <div className={`rounded-lg p-4 text-sm ${
          (discoverStatus || actionStatus || '').includes('失败')
            ? 'bg-down/10 border border-down/20 text-down'
            : 'bg-up/10 border border-up/20 text-up'
        }`}>
          {actionStatus || discoverStatus}
        </div>
      )}

      <section className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-7 gap-3">
        <div className="bg-surface border border-border rounded-lg p-4">
          <div className="text-xs text-text-muted">需要处理</div>
          <div className="text-2xl font-bold text-accent mt-1">{sourceStats.attention}</div>
        </div>
        <div className="bg-surface border border-border rounded-lg p-4">
          <div className="text-xs text-text-muted">全部信源</div>
          <div className="text-2xl font-bold text-text mt-1">{sourceStats.total}</div>
        </div>
        <div className="bg-surface border border-border rounded-lg p-4">
          <div className="text-xs text-text-muted">网站源</div>
          <div className="text-2xl font-bold text-text mt-1">{sourceStats.web}</div>
        </div>
        <div className="bg-surface border border-border rounded-lg p-4">
          <div className="text-xs text-text-muted">公众号源</div>
          <div className="text-2xl font-bold text-primary mt-1">{sourceStats.wechat}</div>
        </div>
        <div className="bg-surface border border-border rounded-lg p-4">
          <div className="text-xs text-text-muted">已启用</div>
          <div className="text-2xl font-bold text-up mt-1">{sourceStats.active}</div>
        </div>
        <div className="bg-surface border border-border rounded-lg p-4">
          <div className="text-xs text-text-muted">待审核</div>
          <div className="text-2xl font-bold text-accent mt-1">{sourceStats.pending}</div>
        </div>
        <div className="bg-surface border border-border rounded-lg p-4">
          <div className="text-xs text-text-muted">已暂停</div>
          <div className="text-2xl font-bold text-text-muted mt-1">{sourceStats.paused}</div>
        </div>
      </section>

      {sourceStats.wechat > 0 && (
        <section className="bg-primary/5 rounded-lg border border-primary/20 p-4">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h3 className="font-heading font-semibold text-text">微信公众号源需要文章 URL 激活</h3>
              <p className="text-sm text-text-secondary mt-1">
                当前公众号源已进入管理库，但微信平台不能像普通网站栏目一样直接遍历抓取。
                系统会自动维护源清单；当看到高质量公众号文章时，到“数据采集”页粘贴文章链接即可入库，质量分和内容数会自动回写。
              </p>
            </div>
            <a
              href="/admin/collect"
              className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast flex-shrink-0"
            >
              去接入微信文章
            </a>
          </div>
        </section>
      )}

      {/* 筛选器 */}
      <div className="flex flex-wrap gap-2">
        {(['attention', 'all', 'active', 'pending'] as const).map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`px-4 py-2 rounded-md text-sm font-medium transition-fast ${
              filter === f
                ? 'bg-primary text-white'
                : 'bg-surface border border-border text-text-secondary hover:border-primary'
            }`}
          >
            {f === 'attention' ? '需要处理' : f === 'all' ? '全部' : f === 'active' ? '已启用' : '待审核'}
          </button>
        ))}
        <span className="w-px bg-border mx-1"></span>
        {(['all', 'web', 'wechat'] as const).map((f) => (
          <button
            key={f}
            onClick={() => setTypeFilter(f)}
            className={`px-4 py-2 rounded-md text-sm font-medium transition-fast ${
              typeFilter === f
                ? 'bg-primary text-white'
                : 'bg-surface border border-border text-text-secondary hover:border-primary'
            }`}
          >
            {f === 'all' ? '全部类型' : f === 'web' ? '网站源' : '公众号源'}
          </button>
        ))}
      </div>

      {/* 信息源列表 */}
      <div className="bg-surface rounded-lg border border-border">
        <div className="px-4 py-3 border-b border-border">
          <h2 className="font-heading font-semibold text-text">
            {filter === 'attention' ? '需要处理的信源' : filter === 'active' ? '已启用信源' : filter === 'pending' ? '待审核信源' : '全部信源'}
          </h2>
          <p className="text-xs text-text-muted mt-1">
            {filter === 'attention'
              ? '这里只放需要人工判断或补材料的项目；没有项目时，说明当前信源体系可以自动运行。'
              : '用于排查和复核，不建议日常逐条操作。'}
          </p>
        </div>
        {loading ? (
          <div className="p-8 text-center text-text-muted">加载中...</div>
        ) : visibleSources.length === 0 ? (
          <div className="p-8 text-center text-text-muted">
            {filter === 'attention' ? '当前没有需要人工处理的信源' : '暂无信息源'}
          </div>
        ) : (
          <div>
            {/* 列表头：批量选择 */}
            <div className="flex items-center gap-3 px-4 py-2.5 border-b border-border bg-bg/30">
              <input
                type="checkbox"
                checked={selectedIds.size === visibleSources.length && visibleSources.length > 0}
                onChange={toggleSelectAll}
                className="w-4 h-4 rounded border-border text-primary focus:ring-primary"
              />
              <span className="text-xs text-text-muted">{selectedIds.size > 0 ? `已选 ${selectedIds.size} 条` : `共 ${visibleSources.length} 条`}</span>
              {selectedIds.size > 0 && (
                <div className="flex gap-2 ml-auto">
                  <button onClick={() => batchAction('approve')} className="px-3 py-1 bg-up text-white rounded text-xs font-medium hover:bg-up/90 transition-fast">批量启用</button>
                  <button onClick={() => batchAction('reject')} className="px-3 py-1 bg-down text-white rounded text-xs font-medium hover:bg-down/90 transition-fast">批量禁用</button>
                  <button onClick={() => batchAction('delete')} className="px-3 py-1 border border-down text-down rounded text-xs font-medium hover:bg-down/5 transition-fast">批量删除</button>
                  <button onClick={() => setSelectedIds(new Set())} className="px-3 py-1 border border-border text-text-muted rounded text-xs font-medium hover:bg-surface transition-fast">取消</button>
                </div>
              )}
            </div>
            <div className="divide-y divide-border">
            {visibleSources.map((source) => (
              <div key={source.id} className="p-4 hover:bg-bg/50 transition-fast">
                <div className="flex items-start gap-3">
                  <input
                    type="checkbox"
                    checked={selectedIds.has(source.id)}
                    onChange={() => toggleSelect(source.id)}
                    className="mt-1.5 w-4 h-4 rounded border-border text-primary focus:ring-primary"
                  />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className={`px-2 py-0.5 text-xs rounded font-medium ${statusColors[source.status] || 'bg-border text-text-muted'}`}>
                        {statusLabels[source.status] || source.status}
                      </span>
                      <span className="text-xs text-text-muted">{source.category}</span>
                      {source.source_type && (
                        <span className="text-xs text-text-muted">{source.source_type === 'wechat' ? '公众号' : '网站'}</span>
                      )}
                      {source.collect_method && (
                        <span className="text-xs text-text-muted">{collectMethodLabels[source.collect_method] || source.collect_method}</span>
                      )}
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
                      <span>权威: {(source.authority || 0).toFixed(0)}</span>
                      <span>质量: {source.quality_score.toFixed(0)}</span>
                      <span>相关性: {source.relevance_score.toFixed(0)}</span>
                      <span>入库文章: {source.content_count}</span>
                      {source.last_crawled && <span>最近入库: {source.last_crawled.slice(0, 16)}</span>}
                    </div>
                    {source.source_type === 'wechat' && (
                      <div className="mt-3 rounded-md border border-border bg-bg px-3 py-2 text-xs text-text-secondary">
                        <div className="flex flex-wrap gap-x-4 gap-y-1">
                          <span>接入状态: {taskStatusLabels[source.discovery_task?.status || ''] || '未标记'}</span>
                          <span>成功轮次: {source.success_count || 0}</span>
                          <span>失败轮次: {source.failure_count || 0}</span>
                          {source.discovery_task?.updated_at && <span>任务更新: {source.discovery_task.updated_at.slice(0, 16)}</span>}
                        </div>
                        {(source.discovery_task?.last_error || source.last_error || source.disabled_reason) && (
                          <div className="mt-1 text-text-muted line-clamp-2">
                            当前说明: {source.discovery_task?.last_error || source.last_error || source.disabled_reason}
                          </div>
                        )}
                      </div>
                    )}
                    {source.notes && (
                      <p className="text-xs text-text-muted mt-2 line-clamp-2">{source.notes}</p>
                    )}
                  </div>

                  <div className="flex gap-2 flex-shrink-0">
                    {source.source_type === 'wechat' && (
                      <button
                        onClick={() => enqueueSourceTask(source)}
                        disabled={busySourceIds.has(source.id)}
                        className="px-3 py-1.5 border border-primary text-primary rounded text-xs font-medium hover:bg-primary/5 transition-fast"
                      >
                        {busySourceIds.has(source.id) ? '处理中...' : '标记待接入'}
                      </button>
                    )}
                    {source.source_type === 'wechat' && (
                      <a
                        href="/admin/collect"
                        className="px-3 py-1.5 bg-primary text-white rounded text-xs font-medium hover:bg-primary-dark transition-fast"
                      >
                        接入微信文章
                      </a>
                    )}
                    {source.status === 'pending' && (
                      <>
                        <button
                          onClick={() => approveSource(source.id)}
                          disabled={busySourceIds.has(source.id)}
                          className="px-3 py-1.5 bg-up text-white rounded text-xs font-medium hover:bg-up/90 transition-fast"
                        >
                          {busySourceIds.has(source.id) ? '处理中...' : '启用此源'}
                        </button>
                        <button
                          onClick={() => rejectSource(source.id)}
                          disabled={busySourceIds.has(source.id)}
                          className="px-3 py-1.5 bg-down text-white rounded text-xs font-medium hover:bg-down/90 transition-fast"
                        >
                          {busySourceIds.has(source.id) ? '处理中...' : '不接入'}
                        </button>
                      </>
                    )}
                    {source.status === 'active' && (
                      <button
                        onClick={() => rejectSource(source.id)}
                        disabled={busySourceIds.has(source.id)}
                        className="px-3 py-1.5 border border-border text-text-secondary rounded text-xs font-medium hover:border-down hover:text-down transition-fast disabled:opacity-50"
                      >
                        {busySourceIds.has(source.id) ? '处理中...' : '禁用'}
                      </button>
                    )}
                    {(source.status === 'rejected' || source.status === 'paused') && (
                      <button
                        onClick={() => approveSource(source.id)}
                        disabled={busySourceIds.has(source.id)}
                        className="px-3 py-1.5 border border-border text-text-secondary rounded text-xs font-medium hover:border-up hover:text-up transition-fast disabled:opacity-50"
                      >
                        {busySourceIds.has(source.id) ? '处理中...' : '启用'}
                      </button>
                    )}
                    <button
                      onClick={() => deleteSource(source.id)}
                      disabled={busySourceIds.has(source.id)}
                      className="px-3 py-1.5 border border-border text-text-muted rounded text-xs font-medium hover:border-down hover:text-down transition-fast disabled:opacity-50"
                    >
                      {busySourceIds.has(source.id) ? '处理中...' : '删除'}
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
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
