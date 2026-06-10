// 价格采集Tab - 显示价格数据源状态和手动采集

import { useEffect, useState } from 'react';
import { ProgressBar } from '../../components/admin/ProgressBar';
import { cn } from '../../utils';

interface PriceSource {
  key: string;
  label: string;
  latestDate: string;
  status: string;
}

interface ScheduleItem {
  key: string;
  label: string;
  cron: string;
  description: string;
  lastRun?: string | null;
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

export function PriceCollectTab() {
  const [priceCount, setPriceCount] = useState<number>(0);
  const [latestPriceDate, setLatestPriceDate] = useState<string | null>(null);
  const [schedule, setSchedule] = useState<ScheduleItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [collectTask, setCollectTask] = useState<CollectTask | null>(null);
  const [polling, setPolling] = useState(false);
  const token = localStorage.getItem('admin_token') || '';

  useEffect(() => {
    loadData();
  }, []);

  // 轮询任务状态
  useEffect(() => {
    if (collectTask && (collectTask.status === 'queued' || collectTask.status === 'running')) {
      setPolling(true);
      const timer = setInterval(() => {
        fetchTask(collectTask.id);
      }, 2000);
      return () => clearInterval(timer);
    } else {
      setPolling(false);
    }
  }, [collectTask?.id, collectTask?.status]);

  const loadData = async () => {
    setLoading(true);
    try {
      // 加载仪表盘价格统计
      const statusRes = await fetch('/api/admin/dashboard/status', {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!handleUnauthorized(statusRes) && statusRes.ok) {
        const data = await statusRes.json();
        const count = data.price?.count ?? 0;
        const latestDate = data.price?.latest_date ?? null;
        // 使用 count 和 latestDate 填充 priceSources（数量已在UI中展示）
        setPriceCount(count);
        setLatestPriceDate(latestDate);
      }

      // 加载调度信息（获取每个源的详情）
      const schedRes = await fetch('/api/admin/collect/schedule', {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!handleUnauthorized(schedRes) && schedRes.ok) {
        const data = await schedRes.json();
        const priceKeys = new Set(['cn_down', 'cfd', 'downmall']);
        const priceSchedule = (data.sources || []).filter((s: ScheduleItem) =>
          priceKeys.has(s.key)
        );
        setSchedule(priceSchedule);
      }
    } catch (e) {
      console.error('加载价格采集状态失败:', e);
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

  const startCollect = async (sourceKey: string) => {
    setCollectTask(null);
    try {
      const res = await fetch('/api/admin/tasks', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ taskType: 'source', sources: sourceKey }),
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

  const startAllCollect = async () => {
    setCollectTask(null);
    try {
      const res = await fetch('/api/admin/tasks', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ taskType: 'collect', sources: 'all' }),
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

  if (loading) {
    return <div className="text-text-muted text-sm py-8 text-center">加载中...</div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="font-heading font-semibold text-text text-lg mb-1">价格采集</h2>
        <p className="text-sm text-text-muted">
          管理羽绒金网、中国羽绒信息网、唐贸羽绒城三个固定价格数据源的采集状态
        </p>
      </div>

      {/* 采集状态区 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h3 className="font-heading font-semibold text-text mb-4">数据源状态</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {schedule.map((source) => (
            <div
              key={source.key}
              className="border border-border rounded-lg p-4"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="font-medium text-text text-sm">{source.label}</span>
                <span
                  className={cn(
                    'w-2 h-2 rounded-full',
                    source.lastRun ? 'bg-up' : 'bg-down'
                  )}
                />
              </div>
              <div className="text-xs text-text-muted mb-3">
                {source.lastRun
                  ? `上次采集: ${new Date(source.lastRun).toLocaleString('zh-CN')}`
                  : '暂无采集记录'}
              </div>
              <button
                onClick={() => startCollect(source.key)}
                disabled={polling}
                className="w-full px-3 py-1.5 text-xs font-medium text-primary border border-primary rounded-md hover:bg-primary/5 transition-fast disabled:opacity-50"
              >
                立即采集
              </button>
            </div>
          ))}
          {schedule.length === 0 && (
            <div className="col-span-3 text-sm text-text-muted py-4 text-center">
              暂无调度数据
            </div>
          )}
        </div>
        <div className="mt-3 text-xs text-text-muted">
          价格数据总数: {priceCount} 条
          {latestPriceDate && ` · 最新日期: ${latestPriceDate}`}
        </div>
      </div>

      {/* 调度展示 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h3 className="font-heading font-semibold text-text mb-4">采集调度</h3>
        {schedule.length === 0 ? (
          <p className="text-sm text-text-muted">暂无调度配置</p>
        ) : (
          <div className="space-y-3">
            {schedule.map((item) => (
              <div
                key={item.key}
                className="flex items-center justify-between py-2 border-b border-border last:border-0"
              >
                <div>
                  <span className="text-sm font-medium text-text">{item.label}</span>
                  <span className="text-xs text-text-muted ml-2">
                    {item.description}
                  </span>
                </div>
                <div className="text-xs text-text-muted">
                  <div>调度: {item.cron || '未配置'}</div>
                  {item.lastRun && (
                    <div>
                      上次: {new Date(item.lastRun).toLocaleString('zh-CN')}
                    </div>
                  )}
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
          一键触发所有价格数据源的采集任务，在后台异步执行。
        </p>
        <button
          onClick={startAllCollect}
          disabled={polling}
          className="px-6 py-2.5 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50"
        >
          {polling ? '采集中...' : '一键采集所有价格数据'}
        </button>

        {/* 进度条 */}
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
    </div>
  );
}
