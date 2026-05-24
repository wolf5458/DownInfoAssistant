// 设置页面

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

        {/* 推送设置 */}
        <div className="p-5 flex items-center justify-between">
          <div>
            <h3 className="font-heading font-semibold text-text">价格异动提醒</h3>
            <p className="text-sm text-text-muted mt-1">当价格变动超过阈值时推送通知</p>
          </div>
          <label className="relative inline-flex items-center cursor-pointer">
            <input type="checkbox" className="sr-only peer" defaultChecked />
            <div className="w-11 h-6 bg-border rounded-full peer peer-checked:bg-primary transition-fast after:content-[''] after:absolute after:top-0.5 after:left-0.5 after:bg-white after:rounded-full after:h-5 after:w-5 after:transition-fast peer-checked:after:translate-x-5" />
          </label>
        </div>
      </div>
    </div>
  );
}