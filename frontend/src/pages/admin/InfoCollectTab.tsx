// 信息采集Tab - 网站采集、公众号采集、信息源观察、内容观察

import { useEffect, useState } from 'react';
import { FeedbackSelector } from '../../components/admin/FeedbackSelector';
import { QRLoginModal } from '../../components/admin/QRLoginModal';
import { ProgressBar } from '../../components/admin/ProgressBar';
import { cn } from '../../utils';

interface InfoSource {
  id: number;
  name: string;
  source_type: string;
  url?: string;
  status: string;
  quality_score: number;
  article_count?: number;
  last_article_at?: string;
  discovery_task?: {
    status: string;
    attempts: number;
    last_error?: string;
  };
}

interface NewsItem {
  id: string;
  title: string;
  source: string;
  publishedAt: string;
  relevanceScore: number;
  qualityScore: number;
  category: string;
}

interface PipelineRun {
  id: number;
  started_at: string;
  status: string;
  inserted: number;
}

interface CollectTask {
  id: string;
  status: 'queued' | 'running' | 'success' | 'degraded' | 'failed';
  progress: number;
  message: string;
}

function handleUnauthorized(res: Response) {
  if (res.status !== 401) return false;
  localStorage.removeItem('admin_token');
  localStorage.removeItem('admin_token_expiry');
  window.location.reload();
  return true;
}

const QUALITY_OPTIONS = [
  { value: '', label: '—' },
  { value: 'positive', label: '高' },
  { value: 'neutral', label: '中' },
  { value: 'negative', label: '低' },
];

export function InfoCollectTab() {
  const [webSources, setWebSources] = useState<InfoSource[]>([]);
  const [wechatSources, setWechatSources] = useState<InfoSource[]>([]);
  const [pendingSources, setPendingSources] = useState<InfoSource[]>([]);
  const [maintenanceResult, setMaintenanceResult] = useState<{type: string; message: string; details: string[]} | null>(null);
  const [recentContent, setRecentContent] = useState<NewsItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [qrModalOpen, setQrModalOpen] = useState(false);
  const [exporterBaseUrl, setExporterBaseUrl] = useState('https://down.mptext.top');
  const [wechatCookieWarning, setWechatCookieWarning] = useState(false);
  const [feedbackSubmitting, setFeedbackSubmitting] = useState<number | null>(null);
  const [sourceRatings, setSourceRatings] = useState<Record<number, string>>({});
  const [contentActions, setContentActions] = useState<Record<string, string>>({});
  const [collectTask, setCollectTask] = useState<CollectTask | null>(null);
  const [polling, setPolling] = useState(false);
  const [verifyingLogin, setVerifyingLogin] = useState(false);
  const [loginVerified, setLoginVerified] = useState<'pending' | 'success' | 'failed' | null>(null);

  // 信息源新增表单
  const [showAddSourceForm, setShowAddSourceForm] = useState(false);
  const [newSource, setNewSource] = useState({ name: '', url: '', source_type: 'web', category: '行业动态' });
  const [addSourceStatus, setAddSourceStatus] = useState<string | null>(null);
  const [maintenanceStatus, setMaintenanceStatus] = useState<string | null>(null);

  const token = localStorage.getItem('admin_token') || '';

  useEffect(() => {
    loadData();
  }, []);

  useEffect(() => {
    if (collectTask && (collectTask.status === 'queued' || collectTask.status === 'running')) {
      setPolling(true);
      const timer = setInterval(() => fetchTask(collectTask.id), 2000);
      return () => clearInterval(timer);
    } else {
      setPolling(false);
    }
  }, [collectTask?.id, collectTask?.status]);

  const loadData = async () => {
    setLoading(true);
    try {
      // 加载信息源
      const sourcesRes = await fetch('/api/admin/sources?status=active', {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!handleUnauthorized(sourcesRes) && sourcesRes.ok) {
        const data = await sourcesRes.json();
        const sources: InfoSource[] = data.sources || [];
        setWebSources(sources.filter((s) => s.source_type === 'web'));
        setWechatSources(sources.filter((s) => s.source_type === 'wechat'));
      }

      // 加载待处理源（发现的新候选源）
      try {
        const pendingRes = await fetch('/api/admin/sources?status=pending', {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (pendingRes.ok) {
          const pendingData = await pendingRes.json();
          setPendingSources(pendingData.sources || []);
        }
      } catch { /* ignore */ }

      // 加载exporter状态
      try {
        const expRes = await fetch('/api/admin/wechat/exporter/status', {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (expRes.ok) {
          const expData = await expRes.json();
          setExporterBaseUrl(expData.baseUrl || 'https://down.mptext.top');
          setWechatCookieWarning(
            expData.configured && !expData.ok
          );
        }
      } catch { /* ignore */ }

      // 加载最新内容
      try {
        const pipeRes = await fetch('/api/admin/pipeline/runs?limit=1', {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (pipeRes.ok) {
          const pipeData = await pipeRes.json();
          const runs: PipelineRun[] = pipeData.runs || [];
          if (runs.length > 0) {
            // 获取最新新闻
            const newsRes = await fetch('/api/news?limit=10', {
              headers: { Authorization: `Bearer ${token}` },
            });
            if (newsRes.ok) {
              const newsData = await newsRes.json();
              setRecentContent(newsData.items || []);
            }
          }
        }
      } catch { /* ignore */ }
    } catch (e) {
      console.error('加载信息采集状态失败:', e);
    } finally {
      setLoading(false);
    }
  };

  const fetchTask = async (taskId: string) => {
    try {
      const res = await fetch(`/api/admin/tasks/${taskId}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (handleUnauthorized(res)) return;
      if (res.ok) {
        setCollectTask(await res.json());
      }
    } catch { /* ignore */ }
  };

  // 扫码登录后验证微信状态（轮询最多3次）
  const verifyWechatLogin = async () => {
    setVerifyingLogin(true);
    setLoginVerified('pending');
    for (let attempt = 0; attempt < 3; attempt++) {
      try {
        const res = await fetch('/api/admin/wechat/exporter/status', {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (res.ok) {
          const data = await res.json();
          if (!(data.configured && !data.ok)) {
            // 登录成功
            setWechatCookieWarning(false);
            setLoginVerified('success');
            setVerifyingLogin(false);
            setTimeout(() => setLoginVerified(null), 4000);
            return;
          }
        }
      } catch { /* ignore */ }
      if (attempt < 2) await new Promise(r => setTimeout(r, 2000));
    }
    // 3次都失败
    setLoginVerified('failed');
    setVerifyingLogin(false);
    setTimeout(() => setLoginVerified(null), 6000);
  };

  // 手动刷新微信状态
  const refreshWechatStatus = async () => {
    try {
      const res = await fetch('/api/admin/wechat/exporter/status', {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data = await res.json();
        setWechatCookieWarning(data.configured && !data.ok);
      }
    } catch { /* ignore */ }
  };

  // 一键智能维护
  const triggerMaintenance = async (type: 'smart') => {
    setMaintenanceStatus('正在执行智能维护：补齐精选源 → 发现候选源 → 自动评估 → 优胜劣汰...');
    setMaintenanceResult(null);
    try {
      const res = await fetch('/api/admin/sources/smart-maintain', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!handleUnauthorized(res) && res.ok) {
        const data = await res.json();
        const r = data.result || {};
        const details: string[] = [];
        if (r.seeded > 0) details.push(`📋 补齐精选源：+${r.seeded} 个`);
        if (r.discovered > 0) details.push(`🔍 发现候选源：+${r.discovered} 个新候选`);
        if (r.auto_activated > 0) {
          const names = r.activated_names || [];
          const nameList = names.length > 0 ? `（${names.slice(0, 5).join('、')}${names.length > 5 ? '等' : ''}）` : '';
          details.push(`✅ 自动启用：${r.auto_activated} 个高分候选源${nameList}`);
        }
        if (r.pending > 0) {
          const pnames = r.pending_names || [];
          const pnameList = pnames.length > 0 ? `（${pnames.slice(0, 5).join('、')}${pnames.length > 5 ? '等' : ''}）` : '';
          details.push(`⏳ 待审核：${r.pending} 个低分候选源${pnameList}需要人工判断`);
        }
        if (r.maintained?.paused > 0) details.push(`🗑️ 淘汰：${r.maintained.paused} 个低质量源已暂停`);
        if (r.maintained?.reactivated > 0) details.push(`🔄 恢复：${r.maintained.reactivated} 个源已重新激活`);
        if (r.maintained?.kept > 0) details.push(`✓ 保持：${r.maintained.kept} 个源状态不变`);

        setMaintenanceResult({
          type: 'smart',
          message: data.message || '智能维护完成',
          details: details.length > 0 ? details : ['信源体系当前健康，无需调整'],
        });
        setMaintenanceStatus(null);
        setTimeout(() => loadData(), 2000);
      } else {
        setMaintenanceResult({
          type: 'smart',
          message: '智能维护失败',
          details: [(await res.json().catch(() => ({}))).detail || '未知错误'],
        });
        setMaintenanceStatus(null);
      }
    } catch (e) {
      setMaintenanceResult({
        type: 'smart',
        message: '智能维护出错',
        details: [e instanceof Error ? e.message : '未知错误'],
      });
      setMaintenanceStatus(null);
    }
  };

  // 手动添加信息源
  const handleAddSource = async () => {
    if (!newSource.name.trim() || !newSource.url.trim()) {
      setAddSourceStatus('请填写名称和URL');
      return;
    }
    setAddSourceStatus('正在添加...');
    try {
      const res = await fetch('/api/admin/sources/add', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify(newSource),
      });
      if (!handleUnauthorized(res) && res.ok) {
        const data = await res.json();
        setAddSourceStatus(`✓ ${data.name || '信息源'} 已添加`);
        setNewSource({ name: '', url: '', source_type: 'web', category: '行业动态' });
        setShowAddSourceForm(false);
        setTimeout(() => { setAddSourceStatus(null); loadData(); }, 3000);
      } else {
        const err = await res.json().catch(() => ({}));
        setAddSourceStatus(err.detail || '添加失败');
      }
    } catch (e) {
      setAddSourceStatus(e instanceof Error ? e.message : '添加失败');
    }
  };

  const startPipeline = async () => {
    setCollectTask(null);
    try {
      const res = await fetch('/api/admin/tasks', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ taskType: 'pipeline', hours: 48 }),
      });
      if (handleUnauthorized(res)) return;
      if (res.ok) {
        const data = await res.json();
        setCollectTask(data);
      }
    } catch (e) {
      console.error('启动采集失败:', e);
    }
  };

  const submitFeedback = async (
    feedbackType: string,
    targetType: string,
    targetId: number
  ) => {
    if (!feedbackType) return;
    setFeedbackSubmitting(targetId);
    try {
      const res = await fetch('/api/admin/feedback', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          feedbackType,
          targetType,
          targetId,
        }),
      });
      if (handleUnauthorized(res)) return;
      if (res.ok) {
        if (targetType === 'source') {
          setSourceRatings((prev) => ({ ...prev, [targetId]: feedbackType }));
        } else if (targetType === 'article') {
          setContentActions((prev) => ({
            ...prev,
            [String(targetId)]: feedbackType,
          }));
        }
      }
    } catch (e) {
      console.error('提交反馈失败:', e);
    } finally {
      setFeedbackSubmitting(null);
    }
  };

  if (loading) {
    return <div className="text-text-muted text-sm py-8 text-center">加载中...</div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="font-heading font-semibold text-text text-lg mb-1">信息采集</h2>
        <p className="text-sm text-text-muted">
          管理网站信息源、公众号信息源，观察AI评定的信息源质量和采集内容
        </p>
      </div>

      {/* 信息源维护入口 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h3 className="font-heading font-semibold text-text mb-3 flex items-center gap-2">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 6v6m0 0v6m0-6h6m-6 0H6" />
          </svg>
          信息源维护
        </h3>
        <p className="text-xs text-text-muted mb-4">
          系统自动补齐精选源、发现候选源、高分自动启用、低分待审核、淘汰低质量源。
          也可手动添加新信息源（网站/RSS/公众号）。
        </p>

        {maintenanceStatus && (
          <div className="mb-3 p-3 rounded bg-primary/5 border border-primary/20 text-sm text-primary flex items-center gap-2">
            <div className="w-4 h-4 border-2 border-primary border-t-transparent rounded-full animate-spin flex-shrink-0" />
            <span>{maintenanceStatus}</span>
          </div>
        )}

        {/* 维护操作结果面板（持久化，需手动关闭） */}
        {maintenanceResult && (
          <div className="mb-3 p-4 rounded-lg border text-sm animate-in fade-in bg-up/5 border-up/20">
            <div className="flex items-center justify-between mb-3 pb-3 border-b border-up/20">
              <span className="font-semibold text-text">
                {maintenanceResult.type === 'smart' && '⚡ '}
                {maintenanceResult.message}
              </span>
              <button
                onClick={() => setMaintenanceResult(null)}
                className="text-xs text-text-muted hover:text-text"
              >
                关闭
              </button>
            </div>
            {maintenanceResult.details.length > 0 && (
              <div className="space-y-1.5">
                {maintenanceResult.details.map((d, i) => (
                  <div key={i} className="text-sm text-text-secondary flex items-center gap-2">
                    <span className="w-1.5 h-1.5 rounded-full bg-primary flex-shrink-0" />
                    {d}
                  </div>
                ))}
              </div>
            )}
            {maintenanceResult.type === 'smart' && (
              <p className="text-xs text-text-muted mt-3 pt-3 border-t border-border">
                低分候选源出现在下方"待处理候选源"区域，可手动启用或不接入。
              </p>
            )}
          </div>
        )}
        {addSourceStatus && (
          <div className="mb-3 p-2 rounded bg-up/10 border border-up/20 text-xs text-up">
            {addSourceStatus}
          </div>
        )}

        <div className="flex flex-wrap gap-2 mb-4">
          <button
            onClick={() => triggerMaintenance('smart')}
            disabled={!!maintenanceStatus}
            className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50 flex items-center gap-2"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
            </svg>
            一键智能维护
          </button>
          <button
            onClick={() => setShowAddSourceForm(!showAddSourceForm)}
            className="px-3 py-1.5 border border-border text-text-secondary rounded-md text-xs font-medium hover:bg-surface transition-fast"
          >
            {showAddSourceForm ? '收起' : '+ 手动添加'}
          </button>
        </div>

        {showAddSourceForm && (
          <div className="border border-border rounded-lg p-4 bg-bg space-y-3">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-text mb-1">名称</label>
                <input
                  value={newSource.name}
                  onChange={e => setNewSource({ ...newSource, name: e.target.value })}
                  placeholder="如：羽绒金网"
                  className="w-full px-3 py-1.5 rounded border border-border bg-surface text-text text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-text mb-1">URL</label>
                <input
                  value={newSource.url}
                  onChange={e => setNewSource({ ...newSource, url: e.target.value })}
                  placeholder={
                    newSource.source_type === 'wechat' ? '公众号文章链接或主页URL'
                    : newSource.source_type === 'rss' ? 'https://example.com/feed.xml'
                    : 'https://...'
                  }
                  className="w-full px-3 py-1.5 rounded border border-border bg-surface text-text text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-text mb-1">类型</label>
                <select
                  value={newSource.source_type}
                  onChange={e => setNewSource({ ...newSource, source_type: e.target.value })}
                  className="w-full px-3 py-1.5 rounded border border-border bg-surface text-text text-xs"
                >
                  <option value="web">网站</option>
                  <option value="rss">RSS</option>
                  <option value="wechat">公众号</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-text mb-1">分类</label>
                <input
                  value={newSource.category}
                  onChange={e => setNewSource({ ...newSource, category: e.target.value })}
                  placeholder="行业动态"
                  className="w-full px-3 py-1.5 rounded border border-border bg-surface text-text text-xs"
                />
              </div>
            </div>
            <div className="flex gap-2">
              <button
                onClick={handleAddSource}
                className="px-4 py-1.5 bg-primary text-white rounded text-xs font-medium hover:bg-primary-dark transition-fast"
              >
                确认添加
              </button>
              <button
                onClick={() => { setShowAddSourceForm(false); setAddSourceStatus(null); }}
                className="px-4 py-1.5 border border-border text-text-muted rounded text-xs font-medium hover:bg-surface transition-fast"
              >
                取消
              </button>
            </div>
          </div>
        )}
      </div>

      {/* 待处理候选源（发现的新源） */}
      {pendingSources.length > 0 && (
        <div className="bg-amber-50 rounded-lg border border-amber-200 p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-heading font-semibold text-text flex items-center gap-2">
              <svg className="w-4 h-4 text-amber-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L4.082 16.5c-.77.833.192 2.5 1.732 2.5z" />
              </svg>
              待处理候选源
              <span className="text-xs text-text-muted font-normal">({pendingSources.length} 个)</span>
            </h3>
            <button
              onClick={loadData}
              className="text-xs text-primary hover:underline"
            >
              刷新
            </button>
          </div>
          <p className="text-xs text-text-muted mb-3">
            以下是由系统发现或你手动添加的新信息源。审核后可启用、禁用或删除。
          </p>
          <div className="space-y-2">
            {pendingSources.slice(0, 10).map((source) => (
              <div key={source.id} className="flex items-center justify-between bg-white rounded border border-border p-3">
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-text truncate">{source.name}</div>
                  <div className="text-xs text-text-muted mt-0.5 truncate">{source.url || '(无URL)'}</div>
                  <div className="text-xs text-text-muted mt-0.5">
                    {source.source_type === 'wechat' ? '公众号' : source.source_type === 'rss' ? 'RSS' : '网站'}
                    {' · '}质量分: {source.quality_score || '-'}
                    {source.discovery_task?.status && (
                      <span className="ml-2 text-amber-600">
                        · 状态: {source.discovery_task.status}
                      </span>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-1 ml-3 flex-shrink-0">
                  <button
                    onClick={async () => {
                      await fetch(`/api/admin/sources/${source.id}/approve`, {
                        method: 'POST',
                        headers: { Authorization: `Bearer ${token}` },
                      });
                      loadData();
                    }}
                    className="px-2 py-1 bg-up/10 text-up rounded text-xs font-medium hover:bg-up/20 transition-fast"
                  >
                    启用
                  </button>
                  <button
                    onClick={async () => {
                      await fetch(`/api/admin/sources/${source.id}/reject`, {
                        method: 'POST',
                        headers: { Authorization: `Bearer ${token}` },
                      });
                      loadData();
                    }}
                    className="px-2 py-1 bg-down/10 text-down rounded text-xs font-medium hover:bg-down/20 transition-fast"
                  >
                    不接入
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 网站采集状态区 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h3 className="font-heading font-semibold text-text mb-4">
          网站采集状态
          <span className="text-xs text-text-muted ml-2 font-normal">
            ({webSources.length} 个活跃源)
          </span>
        </h3>
        {webSources.length === 0 ? (
          <p className="text-sm text-text-muted">暂无活跃网站信息源</p>
        ) : (
          <div className="border border-border rounded-lg overflow-hidden">
            <div className="grid grid-cols-[1fr_80px_120px] gap-3 px-3 py-2 bg-bg text-xs font-semibold text-text-muted">
              <span>名称</span>
              <span className="text-center">质量分</span>
              <span className="text-center">文章数</span>
            </div>
            {webSources.map((source) => (
              <div
                key={source.id}
                className="grid grid-cols-[1fr_80px_120px] gap-3 px-3 py-2 border-t border-border text-xs items-center"
              >
                <span className="text-text truncate" title={source.name}>
                  {source.name}
                </span>
                <span className="text-center text-text-muted">
                  {source.quality_score ?? '-'}
                </span>
                <span className="text-center text-text-muted">
                  {source.article_count ?? '-'}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 公众号采集状态区 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h3 className="font-heading font-semibold text-text mb-4">
          公众号采集状态
          <span className="text-xs text-text-muted ml-2 font-normal">
            ({wechatSources.length} 个活跃源)
          </span>
        </h3>

        {wechatCookieWarning && (
          <div className="mb-4 p-3 rounded-lg bg-amber-50 border border-amber-200 text-sm text-amber-800">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div>
                <span className="font-medium">⚠ 微信公众号Cookie即将过期</span>
                <span className="ml-2 text-xs">请尽快扫码登录以保持采集正常</span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={refreshWechatStatus}
                  className="px-3 py-1.5 border border-amber-300 text-amber-700 rounded-md text-xs font-medium hover:bg-amber-100 transition-fast"
                >
                  刷新状态
                </button>
                <button
                  onClick={() => setQrModalOpen(true)}
                  className="px-3 py-1.5 bg-primary text-white rounded-md text-xs font-medium hover:bg-primary-dark transition-fast"
                >
                  扫码登录
                </button>
              </div>
            </div>
          </div>
        )}

        {/* 登录验证状态 */}
        {loginVerified === 'pending' && (
          <div className="mb-4 p-3 rounded-lg bg-primary/5 border border-primary/20 text-sm text-primary flex items-center gap-2">
            <div className="w-4 h-4 border-2 border-primary border-t-transparent rounded-full animate-spin" />
            <span>正在验证登录状态，请稍候...</span>
          </div>
        )}
        {loginVerified === 'success' && (
          <div className="mb-4 p-3 rounded-lg bg-up/10 border border-up/20 text-sm text-up flex items-center gap-2">
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
            </svg>
            <span>✓ 登录验证成功，Cookie已更新</span>
          </div>
        )}
        {loginVerified === 'failed' && (
          <div className="mb-4 p-3 rounded-lg bg-down/10 border border-down/20 text-sm text-down flex items-center justify-between">
            <div className="flex items-center gap-2">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
              <span>登录验证超时，请确认已在手机端完成扫描</span>
            </div>
            <button
              onClick={refreshWechatStatus}
              className="px-2 py-1 text-xs font-medium text-down hover:underline"
            >
              手动刷新
            </button>
          </div>
        )}

        {wechatSources.length === 0 ? (
          <p className="text-sm text-text-muted">暂无活跃公众号信息源</p>
        ) : (
          <div className="border border-border rounded-lg overflow-hidden">
            <div className="grid grid-cols-[1fr_100px_80px] gap-3 px-3 py-2 bg-bg text-xs font-semibold text-text-muted">
              <span>名称</span>
              <span className="text-center">质量分</span>
              <span className="text-center">状态</span>
            </div>
            {wechatSources.map((source) => (
              <div
                key={source.id}
                className="grid grid-cols-[1fr_100px_80px] gap-3 px-3 py-2 border-t border-border text-xs items-center"
              >
                <span className="text-text truncate" title={source.name}>
                  {source.name}
                </span>
                <span className="text-center text-text-muted">
                  {source.quality_score ?? '-'}
                </span>
                <span className="text-center">
                  {source.discovery_task?.status === 'failed' ? (
                    <span className="text-down">异常</span>
                  ) : (
                    <span className="text-up">正常</span>
                  )}
                </span>
              </div>
            ))}
          </div>
        )}

        <div className="mt-4">
          <a
            href={`${exporterBaseUrl}/dashboard/account`}
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs text-primary hover:underline"
          >
            打开exporter管理页面 →
          </a>
        </div>
      </div>

      {/* 信息源观察区 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h3 className="font-heading font-semibold text-text mb-4">
          信息源质量评定
          <span className="text-xs text-text-muted ml-2 font-normal">
            AI评分 + 人工反馈
          </span>
        </h3>
        <p className="text-sm text-text-muted mb-4">
          以下为AI评定的信息源质量列表。您可以通过"高/中/低"选择按钮提交人工反馈，
          反馈将用于调整信息源质量分。
        </p>
        <div className="border border-border rounded-lg overflow-hidden">
          <div className="grid grid-cols-[1fr_80px_140px] gap-3 px-3 py-2 bg-bg text-xs font-semibold text-text-muted">
            <span>名称</span>
            <span className="text-center">AI质量分</span>
            <span className="text-center">人工评定</span>
          </div>
          {[...webSources, ...wechatSources]
            .sort((a, b) => (b.quality_score || 0) - (a.quality_score || 0))
            .map((source) => (
              <div
                key={`rating-${source.id}`}
                className="grid grid-cols-[1fr_80px_140px] gap-3 px-3 py-2 border-t border-border text-xs items-center"
              >
                <span className="text-text truncate" title={source.name}>
                  {source.name}
                </span>
                <span className="text-center">
                  <span
                    className={cn(
                      'font-medium',
                      (source.quality_score || 0) >= 70
                        ? 'text-up'
                        : (source.quality_score || 0) >= 40
                          ? 'text-text-secondary'
                          : 'text-down'
                    )}
                  >
                    {source.quality_score ?? '-'}
                  </span>
                </span>
                <span className="flex justify-center">
                  <FeedbackSelector
                    currentValue={sourceRatings[source.id] || ''}
                    onChange={(value) => {
                      if (value) {
                        submitFeedback(value, 'source', source.id);
                      }
                    }}
                    options={QUALITY_OPTIONS}
                  />
                </span>
              </div>
            ))}
        </div>
      </div>

      {/* 内容观察区 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h3 className="font-heading font-semibold text-text mb-4">
          最近采集内容
          <span className="text-xs text-text-muted ml-2 font-normal">
            ({recentContent.length} 条)
          </span>
        </h3>
        {recentContent.length === 0 ? (
          <p className="text-sm text-text-muted">暂无最近采集内容，请先运行采集</p>
        ) : (
          <div className="space-y-3">
            {recentContent.map((item) => (
              <div
                key={item.id}
                className="border border-border rounded-lg p-3"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium text-text truncate">
                      {item.title}
                    </div>
                    <div className="flex items-center gap-3 mt-1 text-xs text-text-muted">
                      <span>{item.source}</span>
                      <span>{item.publishedAt}</span>
                      <span
                        className={cn(
                          'font-medium',
                          item.qualityScore >= 70
                            ? 'text-up'
                            : item.qualityScore >= 40
                              ? 'text-text-secondary'
                              : 'text-down'
                        )}
                      >
                        质量: {item.qualityScore}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    {contentActions[item.id] === 'positive' ? (
                      <span className="text-xs text-up font-medium">已保留</span>
                    ) : contentActions[item.id] === 'negative' ? (
                      <span className="text-xs text-down font-medium">已删除</span>
                    ) : (
                      <>
                        <button
                          onClick={() =>
                            submitFeedback('positive', 'article', Number(item.id))
                          }
                          disabled={feedbackSubmitting === Number(item.id)}
                          className="px-2 py-1 text-xs border border-up text-up rounded hover:bg-up/5 transition-fast disabled:opacity-50"
                        >
                          保留
                        </button>
                        <button
                          onClick={() =>
                            submitFeedback('negative', 'article', Number(item.id))
                          }
                          disabled={feedbackSubmitting === Number(item.id)}
                          className="px-2 py-1 text-xs border border-down text-down rounded hover:bg-down/5 transition-fast disabled:opacity-50"
                        >
                          删除
                        </button>
                      </>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 一键采集 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h3 className="font-heading font-semibold text-text mb-4">手动采集</h3>
        <p className="text-sm text-text-muted mb-4">
          一键运行信息采集全流程，包括网站抓取、微信公众号文章入库、去重评分、信源维护。
        </p>
        <button
          onClick={startPipeline}
          disabled={polling}
          className="px-6 py-2.5 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50"
        >
          {polling ? '采集中...' : '一键采集信息（全流程）'}
        </button>

        {collectTask && (
          <div className="mt-4">
            <ProgressBar
              progress={collectTask.progress || 0}
              status={
                collectTask.status === 'success'
                  ? 'success'
                  : collectTask.status === 'failed'
                    ? 'failed'
                    : 'running'
              }
              message={collectTask.message || '任务已启动'}
            />
          </div>
        )}
      </div>

      {/* 扫码登录弹窗 */}
      <QRLoginModal
        isOpen={qrModalOpen}
        onClose={() => {
          setQrModalOpen(false);
          verifyWechatLogin();
        }}
        exporterBaseUrl={exporterBaseUrl}
      />
    </div>
  );
}
