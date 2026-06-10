// 通用进度条组件
// 显示进度条 + 百分比 + 状态消息

import { cn } from '../../utils';

interface ProgressBarProps {
  progress: number; // 0-100
  status: 'running' | 'success' | 'failed';
  message?: string;
}

export function ProgressBar({ progress, status, message }: ProgressBarProps) {
  const clampedProgress = Math.max(0, Math.min(100, progress));

  const barColor = cn(
    'h-full rounded-full transition-all duration-500',
    status === 'failed'
      ? 'bg-down'
      : status === 'success'
        ? 'bg-up'
        : 'bg-primary'
  );

  const statusLabel =
    status === 'running' ? '运行中'
      : status === 'success' ? '完成'
        : '失败';

  const statusClass = cn(
    'text-xs font-medium',
    status === 'failed'
      ? 'text-down'
      : status === 'success'
        ? 'text-up'
        : 'text-primary'
  );

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-sm text-text-secondary">{message || ''}</span>
        <div className="flex items-center gap-2">
          <span className={statusClass}>{statusLabel}</span>
          <span className="text-sm font-medium text-text">
            {clampedProgress}%
          </span>
        </div>
      </div>
      <div className="h-2 rounded-full bg-bg overflow-hidden">
        <div
          className={barColor}
          style={{ width: `${Math.max(4, clampedProgress)}%` }}
        />
      </div>
    </div>
  );
}
