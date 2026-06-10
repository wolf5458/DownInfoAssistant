// 管理后台首页 - 仪表盘（升级版）
// 系统运行状态、AI协助、机制概览、算法日志、快捷入口

import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { cn } from '../../utils';

interface DashboardStatus {
  price: {
    ok: boolean;
    count: number;
    latest_date: string;
    sources: number;
  };
  info: {
    ok: boolean;
    article_count_48h: number;
    active_sources: number;
    latest_run: { started_at: string; status: string } | null;
  };
  knowledge: {
    ok: boolean;
    new_this_week: number;
  };
  pending_feedback: number;
  wechat_cookie_expiring: boolean;
}

interface AlgorithmLog {
  id: number;
  update_type: string;
  target: string;
  before_value: string;
  after_value: string;
  reason: string;
  feedback_count: number;
  created_at: string;
}

function handleUnauthorized(res: Response) {
  if (res.status !== 401) return false;
  localStorage.removeItem('admin_token');
  localStorage.removeItem('admin_token_expiry');
  window.location.reload();
  return true;
}

export function AdminDashboardPage() {
  const [status, setStatus] = useState<DashboardStatus | null>(null);
  const [algorithmLogs, setAlgorithmLogs] = useState<AlgorithmLog[]>([]);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();
  const token = localStorage.getItem('admin_token') || '';

  useEffect(() => {
    loadAll();
  }, []);

  const loadAll = async () => {
    setLoading(true);
    try {
      // 加载仪表盘状态
      const statusRes = await fetch('/api/admin/dashboard/status', {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!handleUnauthorized(statusRes) && statusRes.ok) {
        setStatus(await statusRes.json());
      }

      // 加载算法更新日志
      const logRes = await fetch('/api/admin/algorithm-log?limit=5', {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!handleUnauthorized(logRes) && logRes.ok) {
        const data = await logRes.json();
        setAlgorithmLogs(data.logs || []);
      }
    } catch (e) {
      console.error('加载仪表盘失败:', e);
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-8 w-48 bg-border rounded animate-pulse" />
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-32 bg-border rounded animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  const priceOk = status?.price?.ok ?? false;
  const infoOk = status?.info?.ok ?? false;
  const knowledgeOk = status?.knowledge?.ok ?? true;
  const cookieExpiring = status?.wechat_cookie_expiring ?? false;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-text">管理仪表盘</h1>
        <p className="text-sm text-text-muted mt-1">系统运行状态概览与人机协作中心</p>
      </div>

      {/* 系统运行状态区（醒目） */}
      <div>
        <h2 className="font-heading font-semibold text-text mb-3">系统运行状态</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {/* 价格采集状态 */}
          <div
            className={cn(
              'bg-surface rounded-lg border p-5',
              priceOk ? 'border-up/30' : 'border-amber-300'
            )}
          >
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-medium text-text text-sm">价格采集</h3>
              <span
                className={cn(
                  'w-2.5 h-2.5 rounded-full',
                  priceOk ? 'bg-up' : 'bg-amber-500'
                )}
              />
            </div>
            <div className="text-2xl font-heading font-bold text-text mb-1">
              {status?.price?.count || 0}
            </div>
            <div className="text-xs text-text-muted">条价格数据</div>
            <div className="mt-2 text-xs text-text-muted">
              数据源: {status?.price?.sources || 0} 个
              {status?.price?.latest_date && (
                <span className="ml-2">· 最新: {status.price.latest_date}</span>
              )}
            </div>
          </div>

          {/* 信息采集状态 */}
          <div
            className={cn(
              'bg-surface rounded-lg border p-5',
              !infoOk ? 'border-amber-300' : 'border-primary/30'
            )}
          >
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-medium text-text text-sm">信息采集</h3>
              <span
                className={cn(
                  'w-2.5 h-2.5 rounded-full',
                  infoOk ? 'bg-up' : 'bg-amber-500'
                )}
              />
            </div>
            <div className="text-2xl font-heading font-bold text-text mb-1">
              {status?.info?.article_count_48h || 0}
            </div>
            <div className="text-xs text-text-muted">
              近期新增：{status?.info?.article_count_48h || 0} 篇
              {cookieExpiring && (
                <span className="text-amber-600 ml-1">⚠ Cookie即将过期</span>
              )}
            </div>
            <div className="mt-2 text-xs text-text-muted">
              活跃信息源: {status?.info?.active_sources || 0} 个
            </div>
          </div>

          {/* 知识采集状态 */}
          <div
            className={cn(
              'bg-surface rounded-lg border p-5',
              knowledgeOk ? 'border-up/30' : 'border-amber-300'
            )}
          >
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-medium text-text text-sm">知识采集</h3>
              <span
                className={cn(
                  'w-2.5 h-2.5 rounded-full',
                  knowledgeOk ? 'bg-up' : 'bg-amber-500'
                )}
              />
            </div>
            <div className="text-2xl font-heading font-bold text-text mb-1">
              {status?.knowledge?.new_this_week || 0}
            </div>
            <div className="text-xs text-text-muted">本周新增知识条目</div>
            <div className="mt-2 text-xs text-text-muted">
              待处理反馈: {status?.pending_feedback ?? 0} 条
            </div>
          </div>
        </div>
      </div>

      {/* AI需要协助区 */}
      {cookieExpiring && (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 flex items-center justify-between">
          <div>
            <div className="font-medium text-amber-800 text-sm">
              🤖 AI需要您的协助
            </div>
            <div className="text-xs text-amber-700 mt-0.5">
              检测到微信公众号Cookie即将过期，请扫码登录以保持采集正常
            </div>
          </div>
          <button
            onClick={() => navigate('/admin/collect?tab=info')}
            className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast whitespace-nowrap"
          >
            去扫码登录
          </button>
        </div>
      )}

      {/* 机制概览区 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">机制概览</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {/* 价格采集机制 */}
          <div className="border border-border rounded-lg p-4">
            <div className="flex items-center gap-2 mb-2">
              <div className="w-8 h-8 rounded-lg bg-up/10 flex items-center justify-center">
                <svg className="w-4 h-4 text-up" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6" />
                </svg>
              </div>
              <span className="font-medium text-text text-sm">价格采集</span>
            </div>
            <p className="text-xs text-text-muted">
              每日自动从羽绒金网、中国羽绒信息网、唐贸羽绒城采集最新报价，多源交叉验证，综合均价计算。
            </p>
          </div>

          {/* 信息筛选机制 */}
          <div className="border border-border rounded-lg p-4">
            <div className="flex items-center gap-2 mb-2">
              <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center">
                <svg className="w-4 h-4 text-primary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 4a1 1 0 011-1h16a1 1 0 011 1v2.586a1 1 0 01-.293.707l-6.414 6.414a1 1 0 00-.293.707V17l-4 4v-6.586a1 1 0 00-.293-.707L3.293 7.293A1 1 0 013 6.586V4z" />
                </svg>
              </div>
              <span className="font-medium text-text text-sm">信息筛选</span>
            </div>
            <p className="text-xs text-text-muted">
              AI评分 + 关键词匹配 + 来源权威度三维评分，确保推送信息的准确性和相关性。
            </p>
          </div>

          {/* 知识转化机制 */}
          <div className="border border-border rounded-lg p-4">
            <div className="flex items-center gap-2 mb-2">
              <div className="w-8 h-8 rounded-lg bg-amber-100 flex items-center justify-center">
                <svg className="w-4 h-4 text-amber-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
                </svg>
              </div>
              <span className="font-medium text-text text-sm">知识转化</span>
            </div>
            <p className="text-xs text-text-muted">
              相关性 &gt; 70% 自动入库，50%-70% 待确认。AI自动分类，人工可复核和调整。
            </p>
          </div>
        </div>

        <div className="mt-4 pt-3 border-t border-border">
          <a
            href="/admin/settings"
            className="text-xs text-primary hover:underline"
          >
            查看详细机制与参数设置 →
          </a>
        </div>
      </div>

      {/* 本周算法更新日志 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">
          本周算法更新日志
        </h2>
        {algorithmLogs.length === 0 ? (
          <p className="text-sm text-text-muted py-4 text-center">
            暂无算法更新记录
          </p>
        ) : (
          <div className="space-y-3">
            {algorithmLogs.map((log) => (
              <div
                key={log.id}
                className="border border-border rounded-lg p-3"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-text">
                      {log.update_type === 'quality_score'
                        ? '信息源质量分调整'
                        : '人工反馈记录'}
                    </div>
                    <div className="text-xs text-text-muted mt-1">
                      {log.reason}
                      {log.before_value && (
                        <span className="ml-2">
                          ({log.before_value} → {log.after_value})
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="text-xs text-text-muted whitespace-nowrap">
                    <div>{log.created_at}</div>
                    {log.feedback_count > 0 && (
                      <div className="text-right">
                        反馈数: {log.feedback_count}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 快捷入口 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">快捷入口</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <button
            onClick={() => navigate('/admin/collect?tab=price')}
            className="border border-border rounded-lg p-4 text-left hover:border-primary hover:shadow-sm transition-fast"
          >
            <div className="p-3 rounded-lg inline-block bg-up/10 text-up mb-3">
              <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
              </svg>
            </div>
            <div className="font-medium text-text text-sm">价格采集</div>
            <div className="text-xs text-text-muted mt-1">管理三大价格数据源</div>
          </button>

          <button
            onClick={() => navigate('/admin/collect?tab=info')}
            className="border border-border rounded-lg p-4 text-left hover:border-primary hover:shadow-sm transition-fast"
          >
            <div className="p-3 rounded-lg inline-block bg-primary/10 text-primary mb-3">
              <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M19 20H5a2 2 0 01-2-2V6a2 2 0 012-2h10a2 2 0 012 2v1m2 13a2 2 0 01-2-2V7m2 13a2 2 0 002-2V9a2 2 0 00-2-2h-2m-4-3H9M7 16h6M7 8h6v4H7V8z" />
              </svg>
            </div>
            <div className="font-medium text-text text-sm">信息采集</div>
            <div className="text-xs text-text-muted mt-1">网站/公众号/质量评定</div>
          </button>

          <button
            onClick={() => navigate('/admin/collect?tab=knowledge')}
            className="border border-border rounded-lg p-4 text-left hover:border-primary hover:shadow-sm transition-fast"
          >
            <div className="p-3 rounded-lg inline-block bg-amber-100 text-amber-600 mb-3">
              <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
              </svg>
            </div>
            <div className="font-medium text-text text-sm">知识采集</div>
            <div className="text-xs text-text-muted mt-1">AI转化/知识库管理</div>
          </button>
        </div>
      </div>
    </div>
  );
}
