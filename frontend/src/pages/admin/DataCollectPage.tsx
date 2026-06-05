// 数据采集控制页面

import { useEffect, useState } from 'react';
import { cn } from '../../utils';

interface CollectLog {
  timestamp: string;
  source: string;
  status: string;
  message: string;
}

interface QueueItem {
  id: number;
  url: string;
  platform: string;
  source_name?: string;
  task_type?: string;
  status: string;
  attempts: number;
  last_error?: string;
  article_id?: number;
  created_at: string;
}

interface PipelineRun {
  id: number;
  started_at: string;
  finished_at: string;
  status: string;
  hours: number;
  ai_enabled: boolean;
  seed_added: boolean;
  inserted: number;
  deduped: number;
  rescored: number;
  source_metrics_updated: boolean;
  wechat_task_result: any;
  wechat_result: any;
  maintenance: any;
  health: any;
  fresh_status: any;
  error: string;
}

interface WechatExporterStatus {
  configured: boolean;
  ok: boolean;
  baseUrl: string;
  message: string;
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
  result?: any;
  error?: string | null;
  logs: { time: string; message: string }[];
}

const queueStatusLabels: Record<string, string> = {
  pending: '待处理',
  running: '处理中',
  done: '已完成',
  failed: '失败',
  needs_url: '需补 URL',
};

const taskTypeLabels: Record<string, string> = {
  article: '文章入库',
  source_discovery: '发现文章',
};

function noticeClass(tone: 'success' | 'warning' | 'error') {
  if (tone === 'error') return 'bg-down/10 text-down border border-down/20';
  if (tone === 'warning') return 'bg-amber-50 text-amber-800 border border-amber-200';
  return 'bg-up/10 text-up border border-up/20';
}

function taskStatusLabel(status: AdminTask['status']) {
  return status === 'queued' ? '排队中'
    : status === 'running' ? '运行中'
      : status === 'success' ? '完成'
        : status === 'degraded' ? '有警告'
          : '失败';
}

function taskStatusClass(status: AdminTask['status']) {
  if (status === 'failed') return 'bg-down/10 text-down border-down/20';
  if (status === 'degraded') return 'bg-amber-50 text-amber-800 border-amber-200';
  if (status === 'success') return 'bg-up/10 text-up border-up/20';
  return 'bg-primary/10 text-primary border-primary/20';
}

interface SourceSchedule {
  key: string;
  label: string;
  enabled: boolean;
  cron: string;
  description: string;
  lastRun?: string | null;
  nextRun?: string | null;
}

interface ScheduleConfig {
  enabled: boolean;
  last_run: string | null;
  last_run_by_source?: Record<string, string>;
  jobs_running: boolean;
  jobs: { id: string; name: string; source: string; next_run: string | null }[];
  sources: SourceSchedule[];
}

function ScheduleSection({ onTaskStarted }: { onTaskStarted?: () => void }) {
  const [schedule, setSchedule] = useState<ScheduleConfig | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [sources, setSources] = useState<SourceSchedule[]>([]);
  const [enabled, setEnabled] = useState(true);
  const token = localStorage.getItem('admin_token') || '';

  const loadSchedule = async () => {
    try {
      const res = await fetch('/api/admin/collect/schedule', {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      setSchedule(data);
      setSources(data.sources || []);
      setEnabled(data.enabled !== false);
    } catch { /* silent */ }
  };

  useEffect(() => { loadSchedule(); }, []);

  const updateSourceCron = (key: string, cron: string) => {
    setSources(prev => prev.map(s => s.key === key ? { ...s, cron } : s));
  };

  const toggleSource = (key: string) => {
    setSources(prev => prev.map(s => s.key === key ? { ...s, enabled: !s.enabled } : s));
  };

  const saveSchedule = async () => {
    setSaving(true);
    setMessage(null);
    try {
      const sourcesObj: Record<string, { enabled: boolean; cron: string; description: string }> = {};
      sources.forEach(s => { sourcesObj[s.key] = { enabled: s.enabled, cron: s.cron, description: s.description }; });
      const res = await fetch('/api/admin/collect/schedule', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ sources: sourcesObj, enabled }),
      });
      if (handleUnauthorized(res)) return;
      if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.detail || '保存失败'); }
      await res.json();
      setMessage('调度配置已保存');
      setTimeout(() => setMessage(null), 3000);
      loadSchedule();
    } catch (e) { setMessage(e instanceof Error ? e.message : '保存失败'); }
    finally { setSaving(false); }
  };

  const runSourceNow = async (sourceKey: string) => {
    setLoading(true);
    setMessage(null);
    try {
      const res = await fetch('/api/admin/tasks', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ taskType: 'source', sources: sourceKey }),
      });
      if (handleUnauthorized(res)) return;
      if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.detail || '执行失败'); }
      const data = await res.json();
      setMessage(`${sources.find(s => s.key === sourceKey)?.label || sourceKey} 已进入后台任务：${data.id}`);
      onTaskStarted?.();
      loadSchedule();
    } catch (e) { setMessage(e instanceof Error ? e.message : '执行失败'); }
    finally { setLoading(false); }
  };

  return (
    <div className="bg-surface rounded-lg border border-border p-5">
      <h2 className="font-heading font-semibold text-text mb-4">自动采集调度</h2>
      <p className="text-sm text-text-muted mb-4">
        按数据源独立设置采集节奏：羽绒金网日更、cfd/唐贸周更。各源可独立启用/禁用，也可随时手动触发。
      </p>

      {message && (
        <div className={`mb-4 p-3 rounded-lg text-sm ${message.includes('失败') || message.includes('异常') ? 'bg-down/10 text-down' : 'bg-up/10 text-up'}`}>
          {message}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3 mb-5">
        <label className="flex items-center gap-2 text-sm text-text">
          <input type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)}
            className="rounded border-border text-primary focus:ring-primary" />
          全局启用调度
        </label>
      </div>

      <div className="space-y-4 mb-5">
        {sources.map((src) => (
          <div key={src.key} className={cn(
            "border rounded-lg p-4 transition-fast",
            src.enabled ? "border-border" : "border-border bg-bg opacity-60"
          )}>
            <div className="flex flex-wrap items-center gap-3 mb-2">
              <span className="font-medium text-text text-sm">{src.label}</span>
              <label className="flex items-center gap-1.5 text-xs text-text-muted">
                <input type="checkbox" checked={src.enabled} onChange={() => toggleSource(src.key)}
                  className="rounded border-border text-primary focus:ring-primary" />
                启用
              </label>
              <span className="text-xs text-text-muted ml-auto">{src.description}</span>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <input value={src.cron} onChange={e => updateSourceCron(src.key, e.target.value)}
                placeholder="cron 表达式，如 0 9 * * 1-5"
                className="px-3 py-1.5 rounded-md border border-border bg-surface text-xs text-text font-mono focus:outline-none focus:border-primary flex-1 min-w-48" />
              <button onClick={() => runSourceNow(src.key)} disabled={loading}
                className="px-3 py-1.5 border border-primary text-primary rounded-md text-xs font-medium hover:bg-primary/5 transition-fast disabled:opacity-50 whitespace-nowrap">
                立即采集
              </button>
            </div>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-muted">
              <span>上次: {src.lastRun ? new Date(src.lastRun).toLocaleString('zh-CN') : '尚未执行'}</span>
              <span>下次: {src.nextRun ? new Date(src.nextRun).toLocaleString('zh-CN') : src.enabled ? '等待调度器注册' : '已禁用'}</span>
            </div>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <button onClick={saveSchedule} disabled={saving}
          className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50">
          {saving ? '保存中...' : '保存配置'}
        </button>
      </div>

      {schedule && (
        <div className="mt-4 text-xs text-text-muted space-y-1">
          {schedule.last_run && <div>上次采集: {schedule.last_run}</div>}
          {schedule.jobs_running && <div>调度器运行中 ({schedule.jobs?.length || 0} 个任务)</div>}
          {schedule.jobs?.map(j => (
            <div key={j.id} className="flex items-center gap-2">
              <span className="text-up">●</span> {j.name}
              {j.next_run && <span className="opacity-60">下次: {j.next_run}</span>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function handleUnauthorized(res: Response) {
  if (res.status !== 401) return false;
  localStorage.removeItem('admin_token');
  localStorage.removeItem('admin_token_expiry');
  window.location.reload();
  return true;
}

export function DataCollectPage() {
  const [collecting, setCollecting] = useState(false);
  const [logs, setLogs] = useState<CollectLog[]>([]);
  const [lastCollectTime, setLastCollectTime] = useState<string | null>(null);
  const [collectResult, setCollectResult] = useState<string | null>(null);

  // WeChat
  const [wechatText, setWechatText] = useState('');
  const [wechatSourceName, setWechatSourceName] = useState('');
  const [wechatQueue, setWechatQueue] = useState<QueueItem[]>([]);
  const [wechatResult, setWechatResult] = useState<string | null>(null);
  const [wechatExporterStatus, setWechatExporterStatus] = useState<WechatExporterStatus | null>(null);
  const [wechatExporterBaseUrl, setWechatExporterBaseUrl] = useState('https://down.mptext.top');
  const [wechatExporterAuthKey, setWechatExporterAuthKey] = useState('');
  const [savingWechatExporter, setSavingWechatExporter] = useState(false);
  const [oneClickWechat, setOneClickWechat] = useState(false);

  // Pipeline
  const [pipelineRuns, setPipelineRuns] = useState<PipelineRun[]>([]);
  const [adminTasks, setAdminTasks] = useState<AdminTask[]>([]);
  const [startingTask, setStartingTask] = useState(false);

  useEffect(() => {
    loadWechatQueue();
    loadWechatExporterStatus();
    loadPipelineRuns();
    loadAdminTasks();
  }, []);

  useEffect(() => {
    const hasRunningTask = adminTasks.some(t => t.status === 'queued' || t.status === 'running');
    if (!hasRunningTask) return;
    const timer = window.setInterval(() => {
      loadAdminTasks();
      loadPipelineRuns();
      loadWechatQueue();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [adminTasks]);

  // ── Pipeline ──
  const loadPipelineRuns = async () => {
    try {
      const res = await fetch('/api/admin/pipeline/runs?limit=5', { headers: { Authorization: `Bearer ${localStorage.getItem('admin_token')}` } });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      setPipelineRuns(data.runs || []);
    } catch { /* silent */ }
  };

  const loadAdminTasks = async () => {
    try {
      const res = await fetch('/api/admin/tasks?limit=8', { headers: { Authorization: `Bearer ${localStorage.getItem('admin_token')}` } });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      setAdminTasks(data.tasks || []);
    } catch { /* silent */ }
  };

  const startAdminTask = async (payload: { taskType: string; sources?: string; hours?: number; limit?: number }) => {
    setStartingTask(true);
    setCollectResult(null);
    try {
      const res = await fetch('/api/admin/tasks', {
        method: 'POST',
        headers: { Authorization: `Bearer ${localStorage.getItem('admin_token')}`, 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (handleUnauthorized(res)) return;
      if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.detail || '任务启动失败'); }
      const data = await res.json();
      setCollectResult(`后台任务已启动：${data.label}（${data.id}）。可在下方“后台任务”查看进度。`);
      setLastCollectTime(new Date().toLocaleString('zh-CN'));
      setAdminTasks(prev => [data, ...prev.filter(t => t.id !== data.id)].slice(0, 8));
      loadPipelineRuns();
      loadWechatQueue();
      loadWechatExporterStatus();
      return data;
    } catch (e) {
      setCollectResult(e instanceof Error ? e.message : '任务启动失败');
      return null;
    } finally { setStartingTask(false); }
  };

  const runFullPipeline = async () => {
    setCollecting(true);
    try {
      await startAdminTask({ taskType: 'pipeline', hours: 48 });
    } finally {
      setCollecting(false);
    }
  };

  // ── Data collection ──
  const runCollect = async (sources?: string) => {
    setCollecting(true);
    try {
      const data = await startAdminTask({ taskType: 'collect', sources: sources || 'all' });
      if (data) setLogs(prev => [{ timestamp: new Date().toISOString(), source: sources || 'all', status: 'running', message: `后台任务已启动：${data.id}` }, ...prev.slice(0, 19)]);
    } finally {
      setCollecting(false);
    }
  };

  // ── WeChat ──
  const loadWechatQueue = async (showFeedback = false) => {
    try {
      const res = await fetch('/api/admin/wechat/queue?limit=20', { headers: { Authorization: `Bearer ${localStorage.getItem('admin_token')}` } });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      setWechatQueue(data.items || []);
      if (showFeedback) setWechatResult(`队列已刷新，当前 ${data.items?.length || 0} 条`);
    } catch { setWechatResult('加载微信队列失败'); }
  };

  const loadWechatExporterStatus = async () => {
    try {
      const res = await fetch('/api/admin/wechat/exporter/status', { headers: { Authorization: `Bearer ${localStorage.getItem('admin_token')}` } });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      setWechatExporterStatus(data);
      if (data.baseUrl) setWechatExporterBaseUrl(data.baseUrl);
    } catch {
      setWechatExporterStatus({ configured: false, ok: false, baseUrl: '', message: '稳定通道状态检查失败' });
    }
  };

  const saveWechatExporterConfig = async () => {
    setSavingWechatExporter(true);
    setWechatResult(null);
    try {
      const res = await fetch('/api/admin/wechat/exporter/config', {
        method: 'POST',
        headers: { Authorization: `Bearer ${localStorage.getItem('admin_token')}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ baseUrl: wechatExporterBaseUrl, authKey: wechatExporterAuthKey }),
      });
      if (handleUnauthorized(res)) return;
      if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.detail || '保存失败'); }
      const data = await res.json();
      setWechatExporterStatus(data);
      setWechatExporterAuthKey('');
      setWechatResult(data.ok ? '稳定通道已保存并校验可用。' : `稳定通道已保存，但校验未通过：${data.message}`);
    } catch (e) { setWechatResult(e instanceof Error ? e.message : '保存失败'); }
    finally { setSavingWechatExporter(false); }
  };

  const oneClickWechatCollect = async () => {
    setOneClickWechat(true);
    setWechatResult(null);
    try {
      const data = await startAdminTask({ taskType: 'wechat', limit: 20 });
      setWechatResult(data ? `微信采集已进入后台任务：${data.id}` : '一键采集启动失败');
      loadWechatQueue();
      loadWechatExporterStatus();
    } finally {
      setOneClickWechat(false);
    }
  };

  const enqueueWechatUrls = async () => {
    setWechatResult(null);
    try {
      const res = await fetch('/api/admin/wechat/urls', {
        method: 'POST',
        headers: { Authorization: `Bearer ${localStorage.getItem('admin_token')}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: wechatText, sourceName: wechatSourceName || undefined, priority: 10 }),
      });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      setWechatResult(`识别 ${data.totalUrls || 0} 个链接，新增 ${data.inserted || 0} 个，已存在 ${data.skipped || 0} 个`);
      setWechatText('');
      loadWechatQueue();
    } catch { setWechatResult('加入队列失败'); }
  };

  const dataSources = [
    { id: 'cn_down', name: '羽绒金网', description: '中国羽绒金网价格数据' },
    { id: 'cfd', name: '中国羽绒信息网', description: '中国羽绒工业协会官网' },
    { id: 'downmall', name: '唐贸羽绒城', description: '唐贸羽绒城价格数据' },
    { id: 'news', name: '行业信息流', description: '行业网站/RSS/TrendRadar 信息采集' },
  ];

  const runStatusIcon = (s: string) => s === 'success' ? '✓' : s === 'degraded' ? '⚠' : s === 'failed' ? '✗' : '?';
  const runStatusColor = (s: string) => s === 'success' ? 'text-up' : s === 'degraded' ? 'text-amber-600' : 'text-down';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-text">数据采集</h1>
        <p className="text-sm text-text-muted mt-1">触发行情、行业新闻、微信公众号文章入库</p>
      </div>

      {/* ── 一键运行全流程 ── */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">一键运行全流程</h2>
        <p className="text-sm text-text-muted mb-4">自动采集所有价格+新闻+微信，去重评分维护信源，无需逐一点击。</p>
        <div className="flex items-center gap-4">
          <button onClick={runFullPipeline} disabled={collecting || startingTask}
            className="px-6 py-3 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50">
            {collecting || startingTask ? '正在启动...' : '运行全流程'}
          </button>
          {lastCollectTime && <span className="text-sm text-text-muted">上次: {lastCollectTime}</span>}
        </div>
        {collectResult && (
          <div className={`mt-4 p-4 rounded-lg text-sm ${
            noticeClass(collectResult.includes('失败') || collectResult.includes('异常') ? 'error' : collectResult.includes('健康警告') ? 'warning' : 'success')
          }`}>
            {collectResult}
          </div>
        )}
      </div>

      {/* ── 后台任务 ── */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <div className="flex items-center justify-between gap-4 mb-4">
          <div>
            <h2 className="font-heading font-semibold text-text">后台任务</h2>
            <p className="text-sm text-text-muted mt-1">采集任务会在后台运行，页面无需等待；失败原因和最近进度会保留在这里。</p>
          </div>
          <button onClick={loadAdminTasks}
            className="px-3 py-2 border border-border text-text-secondary rounded-md text-sm hover:border-primary hover:text-primary transition-fast">
            刷新
          </button>
        </div>
        {adminTasks.length === 0 ? (
          <div className="text-sm text-text-muted py-6 text-center">暂无后台任务</div>
        ) : (
          <div className="space-y-3">
            {adminTasks.map((task) => (
              <div key={task.id} className="border border-border rounded-lg p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium text-text text-sm">{task.label}</span>
                      <span className={cn("text-xs px-2 py-0.5 rounded-full border", taskStatusClass(task.status))}>
                        {taskStatusLabel(task.status)}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-text-muted">
                      {task.id} · {new Date(task.startedAt).toLocaleString('zh-CN')}
                      {task.finishedAt ? ` ~ ${new Date(task.finishedAt).toLocaleString('zh-CN')}` : ''}
                    </div>
                  </div>
                  <div className="text-xs text-text-muted">{task.progress || 0}%</div>
                </div>
                <div className="mt-3 h-2 rounded-full bg-bg overflow-hidden">
                  <div className={cn("h-full rounded-full transition-all", task.status === 'failed' ? 'bg-down' : task.status === 'degraded' ? 'bg-amber-500' : 'bg-primary')}
                    style={{ width: `${Math.max(4, task.progress || 0)}%` }} />
                </div>
                <div className={cn("mt-3 text-sm", task.status === 'failed' ? 'text-down' : 'text-text-secondary')}>
                  {task.message || task.error || '等待任务输出'}
                </div>
                {task.logs?.length > 0 && (
                  <div className="mt-2 space-y-1">
                    {task.logs.slice(-3).map((log, idx) => (
                      <div key={`${task.id}-${idx}`} className="text-xs text-text-muted">
                        {new Date(log.time).toLocaleTimeString('zh-CN')} · {log.message}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ── 自动采集调度 ── */}
      <ScheduleSection onTaskStarted={loadAdminTasks} />

      {/* ── 管道运行记录 ── */}
      {pipelineRuns.length > 0 && (
        <div className="bg-surface rounded-lg border border-border p-5">
          <h2 className="font-heading font-semibold text-text mb-4">管道运行记录</h2>
          <div className="space-y-3">
            {pipelineRuns.map((run) => (
              <div key={run.id} className="border border-border rounded-lg p-4">
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-3">
                    <span className={`text-lg font-bold ${runStatusColor(run.status)}`}>{runStatusIcon(run.status)}</span>
                    <span className="text-sm font-medium text-text">#{run.id} — {run.started_at} ~ {run.finished_at || '运行中'}</span>
                  </div>
                  <span className={`text-xs px-2 py-0.5 rounded-full ${run.status === 'success' ? 'bg-up/10 text-up' : run.status === 'degraded' ? 'bg-amber-100 text-amber-700' : 'bg-down/10 text-down'}`}>
                    {run.status}
                  </span>
                </div>
                <div className="grid grid-cols-2 md:grid-cols-5 gap-2 text-xs text-text-muted">
                  <div>新增: <b className="text-text">{run.inserted}</b></div>
                  <div>去重: <b className="text-text">{run.deduped}</b></div>
                  <div>重评分: <b className="text-text">{run.rescored}</b></div>
                  <div>AI: <b className="text-text">{run.ai_enabled ? '开' : '关'}</b></div>
                  <div>时间窗: <b className="text-text">{run.hours}h</b></div>
                </div>
                {run.health?.issues?.length > 0 && (
                  <div className="mt-2 text-xs text-amber-600">
                    健康警告: {run.health.issues.join('; ')}
                  </div>
                )}
                {run.error && <div className="mt-1 text-xs text-down">{run.error}</div>}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── 分源手动采集（保留用于定向触发） ── */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">分源手动采集</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-4">
          {dataSources.map((source) => (
            <div key={source.id} className="border border-border rounded-lg p-4">
              <h3 className="font-medium text-text mb-1">{source.name}</h3>
              <p className="text-xs text-text-muted mb-3">{source.description}</p>
              <button onClick={() => runCollect(source.id)} disabled={collecting || startingTask}
                className="w-full px-3 py-2 bg-primary/10 text-primary rounded-md text-sm font-medium hover:bg-primary/20 transition-fast disabled:opacity-50">
                {collecting || startingTask ? '启动中...' : '采集'}
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* ── 微信公众号文章 ── */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <div className="flex items-start justify-between gap-4 mb-4">
          <div>
            <h2 className="font-heading font-semibold text-text">微信公众号文章</h2>
            <p className="text-sm text-text-muted mt-1">一键发现+入库公众号文章，稳定通道优先，降级到公开搜索。</p>
          </div>
          <button onClick={() => { loadWechatQueue(true); loadWechatExporterStatus(); }}
            className="px-3 py-2 border border-border text-text-secondary rounded-md text-sm hover:border-primary hover:text-primary transition-fast">
            刷新队列
          </button>
        </div>

        {/* 一键按钮 */}
        <button onClick={oneClickWechatCollect} disabled={oneClickWechat || collecting || startingTask}
          className="w-full py-3 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50 mb-4">
          {oneClickWechat || startingTask ? '正在启动...' : '一键采集微信文章（生成任务 → 处理队列 → 入库）'}
        </button>

        {/* 稳定通道配置 */}
        <div className="mb-4 rounded-lg border border-primary/20 bg-primary/5 px-4 py-3 text-sm text-text-secondary">
          <div className="font-semibold text-text mb-1">当前微信采集链路</div>
          <div>信息源管理中的公众号源 → 生成发现任务 → wechat-article-exporter 登录态文章列表 → 下载正文入库 → 反向更新公众号质量和文章数。</div>
          <div className="mt-1 text-text-muted">降级：未配置 AuthKey、AuthKey 过期或目标公众号关闭搜索时，系统才退回公开搜索；仍找不到时需要人工粘贴 mp.weixin.qq.com 原文链接。</div>
        </div>

        {wechatExporterStatus && (
          <div className={`mb-4 rounded-lg border px-4 py-3 text-sm ${
            wechatExporterStatus.ok ? 'border-up/20 bg-up/10 text-up'
              : wechatExporterStatus.configured ? 'border-amber-300 bg-amber-50 text-amber-800'
              : 'border-border bg-bg text-text-secondary'}`}>
            <div className="font-semibold text-text mb-1">
              稳定通道：{wechatExporterStatus.ok ? '可用' : wechatExporterStatus.configured ? '已配置但不可用' : '未配置'}
            </div>
            <div>{wechatExporterStatus.message}</div>
            {wechatExporterStatus.baseUrl && <div className="mt-1 text-text-muted">服务地址：{wechatExporterStatus.baseUrl}</div>}
          </div>
        )}

        {/* AuthKey 配置 */}
        <div className="mb-4 rounded-lg border border-border bg-bg px-4 py-3">
          <div className="flex flex-wrap items-center gap-3">
            <input value={wechatExporterBaseUrl} onChange={e => setWechatExporterBaseUrl(e.target.value)} placeholder="wechat-article-exporter 服务地址"
              className="min-w-64 flex-1 px-3 py-2 rounded-md border border-border bg-surface text-sm text-text focus:outline-none focus:border-primary" />
            <input value={wechatExporterAuthKey} onChange={e => setWechatExporterAuthKey(e.target.value)} placeholder="粘贴 AuthKey" type="password"
              className="min-w-64 flex-1 px-3 py-2 rounded-md border border-border bg-surface text-sm text-text focus:outline-none focus:border-primary" />
            <button onClick={saveWechatExporterConfig} disabled={savingWechatExporter || !wechatExporterAuthKey.trim()}
              className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50">
              {savingWechatExporter ? '校验中...' : '保存并校验'}
            </button>
            <a href={`${wechatExporterBaseUrl || 'https://down.mptext.top'}/dashboard/account`} target="_blank" rel="noopener noreferrer"
              className="px-4 py-2 border border-border text-text-secondary rounded-md text-sm font-medium hover:border-primary hover:text-primary transition-fast">
              打开扫码登录页
            </a>
            <a href={`${wechatExporterBaseUrl || 'https://down.mptext.top'}/dashboard/api`} target="_blank" rel="noopener noreferrer"
              className="px-4 py-2 border border-border text-text-secondary rounded-md text-sm font-medium hover:border-primary hover:text-primary transition-fast">
              查询 API 密钥
            </a>
          </div>
        </div>

        {/* 手动粘贴链接 */}
        <div className="grid lg:grid-cols-[1fr_260px] gap-3">
          <textarea value={wechatText} onChange={e => setWechatText(e.target.value)} placeholder="粘贴一个或多个 https://mp.weixin.qq.com/s/... 链接"
            className="min-h-32 px-3 py-2 rounded-md border border-border bg-bg text-sm text-text focus:outline-none focus:border-primary" />
          <div className="space-y-3">
            <input value={wechatSourceName} onChange={e => setWechatSourceName(e.target.value)} placeholder="来源/公众号名，可选"
              className="w-full px-3 py-2 rounded-md border border-border bg-bg text-sm text-text focus:outline-none focus:border-primary" />
            <button onClick={enqueueWechatUrls} disabled={!wechatText.trim()}
              className="w-full px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50">
              加入队列
            </button>
          </div>
        </div>

        {wechatQueue.length === 0 && !wechatResult && (
          <div className="mt-4 rounded-lg border border-border bg-bg px-4 py-3 text-sm text-text-secondary">
            当前微信队列为空。点击上方"一键采集微信文章"自动从公众号源发现并入库，或手动粘贴链接加入队列。
          </div>
        )}

        {wechatResult && (
          <div className={`mt-4 p-3 rounded-lg text-sm ${
            noticeClass(wechatResult.includes('失败') ? 'error' : wechatResult.includes('需补') ? 'warning' : 'success')
          }`}>
            {wechatResult}
          </div>
        )}

        {wechatQueue.length > 0 && (
          <div className="mt-4 border border-border rounded-lg overflow-hidden">
            <div className="grid grid-cols-[90px_90px_120px_1fr_70px_70px_50px] gap-3 px-3 py-2 bg-bg text-xs font-semibold text-text-muted">
              <span>状态</span><span>类型</span><span>来源</span><span>链接 / 当前卡点</span><span>尝试</span><span>文章</span><span>操作</span>
            </div>
            {wechatQueue.map((item) => (
              <div key={item.id} className="grid grid-cols-[90px_90px_120px_1fr_70px_70px_50px] gap-3 px-3 py-2 border-t border-border text-xs items-center">
                <span className="font-medium text-text-secondary">{queueStatusLabels[item.status] || item.status}</span>
                <span className="text-text-muted">{taskTypeLabels[item.task_type || 'article'] || item.task_type || '文章入库'}</span>
                <span className="truncate text-text-secondary" title={item.source_name || item.url.replace('wechat-search://', '')}>
                  {item.source_name || item.url.replace('wechat-search://', '') || '-'}
                </span>
                <span className="truncate text-primary" title={item.last_error || item.url}>{item.last_error || item.url}</span>
                <span className="text-text-muted">{item.attempts || 0}</span>
                <span className="text-text-muted">{item.article_id || '-'}</span>
                {(item.status === 'failed' || item.status === 'needs_url') && (
                  <button
                    onClick={async () => {
                      await fetch(`/api/admin/wechat/queue/${item.id}/retry`, {
                        method: 'POST',
                        headers: { Authorization: `Bearer ${localStorage.getItem('admin_token')}` },
                      });
                      loadWechatQueue();
                    }}
                    className="text-xs text-primary hover:underline"
                  >重试</button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ── 采集日志 ── */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">采集日志</h2>
        {logs.length === 0 ? (
          <div className="text-sm text-text-muted py-8 text-center">暂无日志</div>
        ) : (
          <div className="space-y-2">
            {logs.map((log, i) => (
              <div key={i} className={`flex items-center gap-4 py-2 px-3 rounded-md text-sm ${log.status === 'success' ? 'bg-up/5' : log.status === 'running' ? 'bg-primary/5' : 'bg-down/5'}`}>
                <span className="text-xs text-text-muted w-40">{new Date(log.timestamp).toLocaleString('zh-CN')}</span>
                <span className="font-medium text-text w-24">{log.source}</span>
                <span className={`flex-1 ${log.status === 'success' ? 'text-up' : log.status === 'running' ? 'text-primary' : 'text-down'}`}>{log.message}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
