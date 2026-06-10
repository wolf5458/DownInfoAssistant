// 选择题式反馈组件
// 显示一组水平排列的选择按钮，选中项高亮

import { cn } from '../../utils';

export interface FeedbackOption {
  value: string;
  label: string;
  colorClass?: string;
}

interface FeedbackSelectorProps {
  label?: string;
  currentValue: string;
  onChange: (value: string) => void;
  options: FeedbackOption[];
}

export function FeedbackSelector({
  label,
  currentValue,
  onChange,
  options,
}: FeedbackSelectorProps) {
  return (
    <div className="flex items-center gap-2">
      {label && (
        <span className="text-xs text-text-muted whitespace-nowrap">{label}</span>
      )}
      <div className="flex gap-1">
        {options.map((option) => (
          <button
            key={option.value}
            type="button"
            onClick={() => onChange(option.value)}
            className={cn(
              'px-2.5 py-1 rounded text-xs font-medium transition-fast border',
              currentValue === option.value
                ? option.colorClass
                  ? option.colorClass + ' border-current'
                  : 'bg-primary text-white border-primary'
                : 'border-border text-text-muted hover:border-primary/50'
            )}
          >
            {option.label}
          </button>
        ))}
      </div>
    </div>
  );
}
