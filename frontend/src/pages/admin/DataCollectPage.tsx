// 数据采集控制页面

import { useEffect, useState } from 'react';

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
  const [wechatText, setWechatText] = useState('');
  const [wechatSourceName, setWechatSourceName] = useState('');
  const [wechatQueue, setWechatQueue] = useState<QueueItem[]>([]);
  const [wechatResult, setWechatResult] = useState<string | null>(null);

  useEffect(() => {
    loadWechatQueue();
  }, []);

  const runCollect = async (sources?: string) => {
    setCollecting(true);
    setCollectResult(null);

    try {
      const url = sources
        ? `/api/admin/collect?sources=${sources}`
        : '/api/admin/collect';

      const res = await fetch(url, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      if (handleUnauthorized(res)) return;

      const data = await res.json();
      setCollectResult(data.message || '采集完成');
      setLastCollectTime(new Date().toLocaleString('zh-CN'));

      // 添加日志
      setLogs((prev) => [
        {
          timestamp: new Date().toISOString(),
          source: sources || 'all',
          status: 'success',
          message: data.message || '采集完成',
        },
        ...prev.slice(0, 19),
      ]);
    } catch (e) {
      setCollectResult('采集失败');
      setLogs((prev) => [
        {
          timestamp: new Date().toISOString(),
          source: sources || 'all',
          status: 'error',
          message: '采集失败',
        },
        ...prev.slice(0, 19),
      ]);
    } finally {
      setCollecting(false);
    }
  };

  const loadWechatQueue = async (showFeedback = false) => {
    try {
      const res = await fetch('/api/admin/wechat/queue?limit=20', {
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      setWechatQueue(data.items || []);
      if (showFeedback) {
        setWechatResult(`队列已刷新，当前显示 ${data.items?.length || 0} 条`);
      }
    } catch (e) {
      setWechatResult('加载微信队列失败');
    }
  };

  const enqueueWechatUrls = async () => {
    setWechatResult(null);
    try {
      const res = await fetch('/api/admin/wechat/urls', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          text: wechatText,
          sourceName: wechatSourceName || undefined,
          priority: 10,
        }),
      });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      setWechatResult(`识别 ${data.totalUrls || 0} 个链接，新增 ${data.inserted || 0} 个，已存在 ${data.skipped || 0} 个`);
      setWechatText('');
      loadWechatQueue();
    } catch (e) {
      setWechatResult('加入队列失败');
    }
  };

  const processWechatQueue = async () => {
    setCollecting(true);
    setWechatResult(null);
    try {
      const res = await fetch('/api/admin/wechat/process?limit=10', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      const processed = data.processed || 0;
      const success = data.success || 0;
      const failed = data.failed || 0;
      setWechatResult(
        processed === 0
          ? '当前没有待处理的微信文章 URL。先粘贴 mp.weixin.qq.com 文章链接，或生成公众号发现任务。'
          : `处理 ${processed} 条，成功 ${success} 条，失败 ${failed} 条`
      );
      loadWechatQueue();
    } catch (e) {
      setWechatResult('处理微信队列失败');
    } finally {
      setCollecting(false);
    }
  };

  const enqueueWechatSourceTasks = async () => {
    setWechatResult(null);
    try {
      const res = await fetch('/api/admin/wechat/source-tasks?limit=20', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin_token')}`,
        },
      });
      if (handleUnauthorized(res)) return;
      const data = await res.json();
      setWechatResult(`已生成 ${data.inserted || 0} 个公众号文章发现任务，已存在 ${data.skipped || 0} 个`);
      loadWechatQueue();
    } catch (e) {
      setWechatResult('生成公众号任务失败');
    }
  };

  const dataSources = [
    { id: 'cn_down', name: '羽绒金网', description: '中国羽绒金网价格数据' },
    { id: 'cfd', name: '中国羽绒信息网', description: '中国羽绒工业协会官网' },
    { id: 'downmall', name: '唐贸羽绒城', description: '唐贸羽绒城价格数据' },
    { id: 'news', name: '行业信息流', description: '行业网站/RSS/TrendRadar 信息采集' },
    { id: 'wechat', name: '微信文章队列', description: '处理已加入队列的公众号文章 URL' },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-text">数据采集</h1>
        <p className="text-sm text-text-muted mt-1">触发行业新闻、专业知识和微信公众号文章入库</p>
      </div>

      {/* 采集控制 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">手动采集</h2>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mb-6">
          {dataSources.map((source) => (
            <div key={source.id} className="border border-border rounded-lg p-4">
              <h3 className="font-medium text-text mb-1">{source.name}</h3>
              <p className="text-xs text-text-muted mb-3">{source.description}</p>
              <button
                onClick={() => runCollect(source.id)}
                disabled={collecting}
                className="w-full px-3 py-2 bg-primary/10 text-primary rounded-md text-sm font-medium hover:bg-primary/20 transition-fast disabled:opacity-50"
              >
                采集
              </button>
            </div>
          ))}
        </div>

        <div className="flex items-center gap-4">
          <button
            onClick={() => runCollect()}
            disabled={collecting}
            className="px-6 py-3 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50"
          >
            {collecting ? '采集中...' : '采集全部数据源'}
          </button>

          {lastCollectTime && (
            <span className="text-sm text-text-muted">
              上次采集: {lastCollectTime}
            </span>
          )}
        </div>

        {collectResult && (
          <div className={`mt-4 p-4 rounded-lg text-sm ${
            collectResult.includes('失败')
              ? 'bg-down/10 text-down'
              : 'bg-up/10 text-up'
          }`}>
            {collectResult}
          </div>
        )}
      </div>

      {/* 微信文章 URL 队列 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <div className="flex items-start justify-between gap-4 mb-4">
          <div>
            <h2 className="font-heading font-semibold text-text">微信公众号文章接入</h2>
            <p className="text-sm text-text-muted mt-1">粘贴公众号文章 URL，系统会通过 NewsCrawler 提取正文并反向沉淀公众号源</p>
          </div>
          <button
            onClick={() => loadWechatQueue(true)}
            className="px-3 py-2 border border-border text-text-secondary rounded-md text-sm hover:border-primary hover:text-primary transition-fast"
          >
            刷新队列
          </button>
        </div>

        <div className="grid lg:grid-cols-[1fr_260px] gap-3">
          <textarea
            value={wechatText}
            onChange={(e) => setWechatText(e.target.value)}
            placeholder="粘贴一个或多个 https://mp.weixin.qq.com/s/... 链接"
            className="min-h-32 px-3 py-2 rounded-md border border-border bg-bg text-sm text-text focus:outline-none focus:border-primary"
          />
          <div className="space-y-3">
            <input
              value={wechatSourceName}
              onChange={(e) => setWechatSourceName(e.target.value)}
              placeholder="来源/公众号名，可选"
              className="w-full px-3 py-2 rounded-md border border-border bg-bg text-sm text-text focus:outline-none focus:border-primary"
            />
            <button
              onClick={enqueueWechatUrls}
              disabled={!wechatText.trim()}
              className="w-full px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50"
            >
              加入队列
            </button>
            <button
              onClick={processWechatQueue}
              disabled={collecting}
              className="w-full px-4 py-2 bg-primary/10 text-primary rounded-md text-sm font-medium hover:bg-primary/20 transition-fast disabled:opacity-50"
            >
              {collecting ? '处理中...' : '入库微信文章'}
            </button>
            <button
              onClick={enqueueWechatSourceTasks}
              className="w-full px-4 py-2 border border-border text-text-secondary rounded-md text-sm font-medium hover:border-primary hover:text-primary transition-fast"
            >
              生成公众号发现任务
            </button>
          </div>
        </div>

        {wechatQueue.length === 0 && !wechatResult && (
          <div className="mt-4 rounded-lg border border-border bg-bg px-4 py-3 text-sm text-text-secondary">
            当前微信队列为空。请先粘贴公众号文章 URL，或点击“由公众号源生成任务”把待接入公众号转成文章发现任务。
          </div>
        )}

        {wechatResult && (
          <div className={`mt-4 p-3 rounded-lg text-sm ${
            wechatResult.includes('失败') ? 'bg-down/10 text-down' : 'bg-up/10 text-up'
          }`}>
            {wechatResult}
          </div>
        )}

        {wechatQueue.length > 0 && (
          <div className="mt-4 border border-border rounded-lg overflow-hidden">
            <div className="grid grid-cols-[80px_90px_1fr_90px_90px] gap-3 px-3 py-2 bg-bg text-xs font-semibold text-text-muted">
              <span>状态</span>
              <span>类型</span>
              <span>链接 / 说明</span>
              <span>尝试</span>
              <span>文章</span>
            </div>
            {wechatQueue.map((item) => (
              <div key={item.id} className="grid grid-cols-[80px_90px_1fr_90px_90px] gap-3 px-3 py-2 border-t border-border text-xs items-center">
                <span className="text-text-secondary">{item.status}</span>
                <span className="text-text-muted">{item.task_type || 'article'}</span>
                <span className="truncate text-primary" title={item.last_error || item.url}>
                  {item.last_error || item.url}
                </span>
                <span className="text-text-muted">{item.attempts || 0}</span>
                <span className="text-text-muted">{item.article_id || '-'}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 采集日志 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">采集日志</h2>

        {logs.length === 0 ? (
          <div className="text-sm text-text-muted py-8 text-center">暂无日志</div>
        ) : (
          <div className="space-y-2">
            {logs.map((log, i) => (
              <div
                key={i}
                className={`flex items-center gap-4 py-2 px-3 rounded-md text-sm ${
                  log.status === 'success' ? 'bg-up/5' : 'bg-down/5'
                }`}
              >
                <span className="text-xs text-text-muted w-40">
                  {new Date(log.timestamp).toLocaleString('zh-CN')}
                </span>
                <span className="font-medium text-text w-24">{log.source}</span>
                <span className={`flex-1 ${log.status === 'success' ? 'text-up' : 'text-down'}`}>
                  {log.message}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 定时采集配置 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">定时采集配置</h2>
        <div className="text-sm text-text-muted">
          定时采集可通过系统设置或环境变量配置。当前支持：
          <ul className="mt-2 space-y-1 list-disc list-inside">
            <li>每日自动采集（凌晨 2:00）</li>
            <li>每小时采集（可选）</li>
          </ul>
        </div>
      </div>
    </div>
  );
}
