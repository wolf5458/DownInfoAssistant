// 数据采集控制页面

import { useState } from 'react';

interface CollectLog {
  timestamp: string;
  source: string;
  status: string;
  message: string;
}

export function DataCollectPage() {
  const [collecting, setCollecting] = useState(false);
  const [logs, setLogs] = useState<CollectLog[]>([]);
  const [lastCollectTime, setLastCollectTime] = useState<string | null>(null);
  const [collectResult, setCollectResult] = useState<string | null>(null);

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

  const dataSources = [
    { id: 'cn_down', name: '羽绒金网', description: '中国羽绒金网价格数据' },
    { id: 'cfd', name: '中国羽绒信息网', description: '中国羽绒工业协会官网' },
    { id: 'downmall', name: '唐贸羽绒城', description: '唐贸羽绒城价格数据' },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-text">数据采集</h1>
        <p className="text-sm text-text-muted mt-1">手动触发数据采集和查看采集日志</p>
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
