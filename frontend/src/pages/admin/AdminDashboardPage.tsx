// 管理后台首页 - 仪表盘

import { useState, useEffect } from 'react';

interface SystemStatus {
  priceDataCount: number;
  newsCount: number;
  latestPriceDate: string;
  activeSources: number;
  pendingSources: number;
}

export function AdminDashboardPage() {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadStatus() {
      try {
        const res = await fetch('/api/admin/status', {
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
        if (res.ok) {
          const data = await res.json();
          setStatus(data);
        }
      } catch (e) {
        console.error('加载状态失败:', e);
      } finally {
        setLoading(false);
      }
    }
    loadStatus();
  }, []);

  if (loading) {
    return <div className="text-text-muted">加载中...</div>;
  }

  const statCards = [
    {
      label: '价格数据条数',
      value: status?.priceDataCount || 0,
      icon: (
        <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
        </svg>
      ),
      color: 'bg-up/10 text-up',
    },
    {
      label: '新闻数量',
      value: status?.newsCount || 0,
      icon: (
        <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 20H5a2 2 0 01-2-2V6a2 2 0 012-2h10a2 2 0 012 2v1m2 13a2 2 0 01-2-2V7m2 13a2 2 0 002-2V9a2 2 0 00-2-2h-2m-4-3H9M7 16h6M7 8h6v4H7V8z" />
        </svg>
      ),
      color: 'bg-primary/10 text-primary',
    },
    {
      label: '已启用信息源',
      value: status?.activeSources || 0,
      icon: (
        <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
        </svg>
      ),
      color: 'bg-up/10 text-up',
    },
    {
      label: '待审核信息源',
      value: status?.pendingSources || 0,
      icon: (
        <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
      ),
      color: 'bg-amber-100 text-amber-600',
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-text">管理仪表盘</h1>
        <p className="text-sm text-text-muted mt-1">系统运行状态概览</p>
      </div>

      {/* 统计卡片 */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {statCards.map((stat) => (
          <div key={stat.label} className="bg-surface rounded-lg border border-border p-5">
            <div className="flex items-center gap-4">
              <div className={`p-3 rounded-lg ${stat.color}`}>
                {stat.icon}
              </div>
              <div>
                <div className="text-2xl font-heading font-bold text-text">{stat.value}</div>
                <div className="text-sm text-text-muted">{stat.label}</div>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* 最新数据信息 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">数据状态</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="flex items-center justify-between py-3 border-b border-border">
            <span className="text-sm text-text-muted">最新价格数据日期</span>
            <span className="font-medium text-text">{status?.latestPriceDate || '暂无数据'}</span>
          </div>
          <div className="flex items-center justify-between py-3 border-b border-border">
            <span className="text-sm text-text-muted">系统版本</span>
            <span className="font-medium text-text">v2.2.0</span>
          </div>
        </div>
      </div>

      {/* 快捷操作 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">快捷操作</h2>
        <div className="flex flex-wrap gap-3">
          <a
            href="/admin/collect"
            className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast"
          >
            手动采集数据
          </a>
          <a
            href="/admin/sources"
            className="px-4 py-2 border border-border text-text-secondary rounded-md text-sm font-medium hover:border-primary hover:text-primary transition-fast"
          >
            审核信息源
          </a>
          <a
            href="/admin/settings"
            className="px-4 py-2 border border-border text-text-secondary rounded-md text-sm font-medium hover:border-primary hover:text-primary transition-fast"
          >
            系统设置
          </a>
        </div>
      </div>
    </div>
  );
}
