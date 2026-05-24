// 用户偏好设置页面（公开）

import { useUIStore } from '../stores';
import { cn } from '../utils';

export function SettingsPage() {
  const theme = useUIStore((s) => s.theme);
  const setTheme = useUIStore((s) => s.setTheme);

  return (
    <div className="space-y-6">
      <h1 className="font-display text-3xl text-text">设置</h1>

      <div className="bg-surface rounded-lg border border-border shadow-sm divide-y divide-border">
        {/* 主题设置 */}
        <div className="p-5 flex items-center justify-between">
          <div>
            <h3 className="font-heading font-semibold text-text">外观主题</h3>
            <p className="text-sm text-text-muted mt-1">选择浅色或深色模式</p>
          </div>
          <div className="flex gap-2">
            {(['light', 'dark', 'system'] as const).map((t) => (
              <button
                key={t}
                onClick={() => setTheme(t)}
                className={cn(
                  'px-4 py-2 rounded-md text-sm font-medium transition-fast',
                  theme === t
                    ? 'bg-primary text-white'
                    : 'bg-bg border border-border text-text-secondary hover:border-primary'
                )}
              >
                {t === 'light' ? '浅色' : t === 'dark' ? '深色' : '跟随系统'}
              </button>
            ))}
          </div>
        </div>

        {/* 数据更新 */}
        <div className="p-5 flex items-center justify-between">
          <div>
            <h3 className="font-heading font-semibold text-text">数据更新频率</h3>
            <p className="text-sm text-text-muted mt-1">价格数据自动刷新间隔</p>
          </div>
          <select className="px-4 py-2 rounded-md border border-border bg-surface text-text text-sm">
            <option>每 5 分钟</option>
            <option>每 15 分钟</option>
            <option>每 30 分钟</option>
            <option>每小时</option>
          </select>
        </div>
      </div>

      {/* 管理员入口 */}
      <div className="bg-primary/5 rounded-lg border border-primary/20 p-5">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="font-heading font-semibold text-text">管理后台</h3>
            <p className="text-sm text-text-muted mt-1">仅限管理员访问</p>
          </div>
          <a
            href="/admin"
            className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast"
          >
            进入管理后台
          </a>
        </div>
      </div>

      {/* 关于 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h3 className="font-heading font-semibold text-text mb-2">关于羽绒行情助手</h3>
        <p className="text-sm text-text-secondary leading-relaxed">
          羽绒行情助手是一个专注于羽绒行业的信息服务平台，提供实时价格行情、行业新闻、
          采购建议和专业知识。数据来源于羽绒金网、中国羽绒信息网、唐贸羽绒城等权威渠道，
          并结合 AI 技术提供智能分析。
        </p>
        <div className="mt-4 text-xs text-text-muted">
          版本 2.2.0 · 数据每日更新
        </div>
      </div>
    </div>
  );
}
