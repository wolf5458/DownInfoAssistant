import { useState, useMemo, Fragment } from 'react';
import { cn, formatPrice, formatChange, formatChangePercent } from '../../utils';
import type { PriceEntry, Standard } from '../../types';

// ── 数据源名称映射 ──
const SOURCE_NAMES: Record<string, string> = {
  cn_down: '羽绒金网',
  cfd: '中国羽绒信息网',
  downmall: '唐贸羽绒城',
};

// ── 数据源简称（明细表 / 卡片标签）──
const SOURCE_SHORT_NAMES: Record<string, string> = {
  cn_down: '羽金',
  cfd: '中羽',
  downmall: '唐贸',
  // 中文全名也兜底支持
  '羽绒金网': '羽金',
  '中国羽绒信息网': '中羽',
  '唐贸羽绒城': '唐贸',
};

// ── 算法名称映射 ──
const ALGORITHM_NAMES: Record<string, string> = {
  three_source_avg: '三源',
  two_source_avg: '双源',
  single_source: '单源',
  no_data: '无数据',
};

// ── 完整标准列表（与后端 data_model.py 保持一致）──
const ALL_STANDARDS = [
  { code: 'GB', label: '国标' },
  { code: 'FB', label: '服装标' },
  { code: 'QB', label: '寝具标' },
  { code: 'EN', label: '欧标' },
  { code: 'US', label: '美标' },
  { code: 'JP', label: '日标' },
];

// ── 价格快照卡片 ──
interface PriceCardProps {
  label: string;
  price: number;
  unit?: string;
  change: number;
  changePercent: number;
}

export function PriceCard({ label, price, unit = '/kg', change, changePercent }: PriceCardProps) {
  const trendClass = change > 0 ? 'text-up' : change < 0 ? 'text-down' : 'text-text-muted';

  return (
    <div className="p-4 rounded-lg bg-bg border border-border hover:shadow-lg hover:-translate-y-1 transition-normal card-lift">
      <div className="text-xs text-text-muted font-medium mb-1.5 flex items-center gap-1">
        <svg className="w-3.5 h-3.5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <polyline points="23 6 13.5 15.5 8.5 10.5 1 18" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <span className="truncate">{label}</span>
      </div>
      <div className="font-heading text-2xl font-semibold tracking-tight leading-tight text-text">
        ¥{formatPrice(price)}
        <span className="text-xs text-text-muted font-body font-normal ml-1">{unit}</span>
      </div>
      <div className={cn('text-xs font-semibold mt-1.5 flex items-center gap-1 font-heading', trendClass)}>
        {change > 0 ? (
          <svg className="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <polyline points="18 15 12 9 6 15" strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        ) : change < 0 ? (
          <svg className="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <polyline points="6 9 12 15 18 9" strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        ) : (
          <svg className="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <line x1="5" y1="12" x2="19" y2="12" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        )}
        <span>{formatChangePercent(changePercent)}</span>
      </div>
    </div>
  );
}

// ── 综合报价卡片（增强版） ──
interface OurPriceCardProps {
  label: string;
  ourPrice: number;
  algorithm: string;
  sourceCount: number;
  change: number;
  sourcePrices?: Record<string, {
    unitPrice: number;
    date: string;
    sevenDayFluctuation: number;
    isFallback?: boolean;
    isOutlier?: boolean;
  }>;
}

export function OurPriceCard({ label, ourPrice, algorithm, sourceCount, change, sourcePrices }: OurPriceCardProps) {
  const [expanded, setExpanded] = useState(false);
  const trendClass = change > 0 ? 'text-up' : change < 0 ? 'text-down' : 'text-text-muted';

  // 拆分 label: "白鸭绒 90%" -> name="白鸭绒" spec="90%"
  const [labelName, labelSpec = ''] = label.split(' ');

  return (
    <div
      className={cn(
        "p-4 rounded-lg bg-gradient-to-br from-primary/5 via-primary/8 to-primary/12 border border-primary/25 hover:shadow-lg hover:-translate-y-1 transition-normal cursor-pointer card-lift",
        expanded && "ring-2 ring-primary/30 shadow-md"
      )}
      onClick={() => setExpanded(!expanded)}
    >
      {/* 标签：品类 + 绒子含量 */}
      <div className="text-xs font-medium mb-1.5 flex items-center gap-1.5">
        <svg className="w-3.5 h-3.5 flex-shrink-0 text-primary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <polyline points="23 6 13.5 15.5 8.5 10.5 1 18" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <span className="text-text-muted truncate">{labelName}</span>
        {labelSpec && (
          <span className="ml-auto text-[11px] font-semibold text-primary bg-primary/10 px-1.5 py-0.5 rounded">
            绒子 {labelSpec}
          </span>
        )}
      </div>

      {/* 综合报价 */}
      <div className="font-heading text-2xl font-bold tracking-tight leading-tight text-primary">
        ¥{formatPrice(ourPrice)}
        <span className="text-xs text-text-muted font-body font-normal ml-1">/kg</span>
      </div>

      {/* 涨跌幅 */}
      <div className={cn('text-xs font-semibold mt-1.5 flex items-center gap-1 font-heading', trendClass)}>
        {change > 0 ? (
          <svg className="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <polyline points="18 15 12 9 6 15" strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        ) : change < 0 ? (
          <svg className="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <polyline points="6 9 12 15 18 9" strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        ) : (
          <svg className="w-3 h-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <line x1="5" y1="12" x2="19" y2="12" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        )}
        <span>{formatChangePercent(change)}</span>
        <span className="text-text-muted ml-auto flex items-center gap-1">
          <span className="w-1.5 h-1.5 rounded-full bg-primary/50"></span>
          {ALGORITHM_NAMES[algorithm] ?? `${sourceCount}源`}
        </span>
      </div>

      {/* 展开后显示各来源价格 */}
      {expanded && sourcePrices && Object.keys(sourcePrices).length > 0 && (
        <div className="mt-3 pt-3 border-t border-primary/20 space-y-1.5">
          {Object.entries(sourcePrices).map(([src, data]) => (
            <div key={src} className="flex items-center justify-between text-xs">
              <span className="text-text-muted">
                {SOURCE_SHORT_NAMES[src] || SOURCE_NAMES[src] || src}
                {data.isFallback && <span className="ml-1 text-accent">回补</span>}
                {data.isOutlier && <span className="ml-1 text-down">异常</span>}
              </span>
              <span className={cn("font-medium", data.isOutlier ? "text-down line-through" : "text-text")}>
                ¥{formatPrice(data.unitPrice)}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── 筛选芯片 ──
interface ChipProps {
  label: string;
  active?: boolean;
  disabled?: boolean;
  onClick?: () => void;
}

export function Chip({ label, active, disabled, onClick }: ChipProps) {
  return (
    <button
      onClick={disabled ? undefined : onClick}
      className={cn(
        'text-xs font-medium px-3 py-1.5 rounded-full border-[1.5px] transition-fast whitespace-nowrap select-none',
        disabled
          ? 'border-border/50 bg-surface text-text-muted/40 cursor-not-allowed'
          : active
            ? 'border-primary bg-primary text-primary-contrast font-semibold shadow-sm btn-press'
            : 'border-border bg-surface text-text-secondary hover:border-primary hover:text-primary btn-press'
      )}
    >
      {label}
    </button>
  );
}

// ── 数据表格 ──
interface DataTableProps {
  entries: PriceEntry[];
  maxRows?: number;
  /** 完整数据集（用于筛选器，不传则使用 entries） */
  allEntries?: PriceEntry[];
}

export function DataTable({ entries, maxRows = 50, allEntries }: DataTableProps) {
  const [selectedStandard, setSelectedStandard] = useState<string | null>(null);
  const [selectedFeatherType, setSelectedFeatherType] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);

  // 用于筛选器的完整数据集
  const fullDataSet = allEntries || entries;

  // 提取数据中存在的标准（用于标记是否有数据）
  const standardsWithData = useMemo(() => {
    const set = new Set(fullDataSet.map(e => e.standard).filter(Boolean));
    return set;
  }, [fullDataSet]);

  const featherTypes = useMemo(() => {
    // 从完整数据集提取品类（排除原料绒/原料毛，它们在下方单独展示）
    const categories = fullDataSet
      .map(e => e.category)
      .filter(c => c && c !== '原料绒' && c !== '原料毛');
    return Array.from(new Set(categories));
  }, [fullDataSet]);

  // 过滤数据 - 从完整数据集过滤，而不是从 entries（可能只有部分数据）
  const filteredEntries = useMemo(() => {
    // 排除原料绒/原料毛（它们在下方"原料行情"区块展示）
    let result = fullDataSet.filter(e => e.category !== '原料绒' && e.category !== '原料毛');
    if (selectedStandard) {
      result = result.filter(e => e.standard === selectedStandard);
    }
    if (selectedFeatherType) {
      result = result.filter(e => e.category === selectedFeatherType);
    }
    return result;
  }, [fullDataSet, selectedStandard, selectedFeatherType]);

  // 按规格优先级排序：90% > 80% > 70% > 其他
  const sortedFilteredEntries = useMemo(() => {
    const specPriority = (spec: string) => {
      if (spec.includes('90')) return 0;
      if (spec.includes('80')) return 1;
      if (spec.includes('70')) return 2;
      return 3;
    };
    return [...filteredEntries].sort((a, b) => specPriority(a.spec) - specPriority(b.spec));
  }, [filteredEntries]);

  // 限制显示数量（最多15条）
  const displayEntries = showAll ? sortedFilteredEntries : sortedFilteredEntries.slice(0, maxRows);

  // 按标准分组
  const groupedEntries = useMemo(() => {
    const groups: Record<string, PriceEntry[]> = {};
    displayEntries.forEach(entry => {
      const key = entry.standard || '其他';
      if (!groups[key]) groups[key] = [];
      groups[key].push(entry);
    });
    return groups;
  }, [displayEntries]);

  return (
    <div className="bg-surface rounded-lg border border-border overflow-hidden shadow-sm">
      <div className="p-5 border-b border-border flex flex-col md:flex-row md:items-center justify-between gap-3">
        <h2 className="font-heading text-lg font-bold text-text">价格明细</h2>
        <div className="flex flex-wrap gap-2 items-center">
          {/* 标准筛选 - 展示完整标准列表 */}
          {ALL_STANDARDS.length > 1 && (
            <div className="flex items-center gap-1.5">
              <span className="text-xs text-text-muted">标准:</span>
              <Chip
                label="全部"
                active={selectedStandard === null}
                onClick={() => setSelectedStandard(null)}
              />
              {ALL_STANDARDS.map(s => {
                // 数据中 standard 可能是 code (GB) 或 label (国标)，检查两种格式
                const hasData = standardsWithData.has(s.code as Standard) || standardsWithData.has(s.label as Standard);
                return (
                  <Chip
                    key={s.code}
                    label={s.label}
                    active={selectedStandard === s.label}
                    onClick={() => setSelectedStandard(selectedStandard === s.label ? null : s.label)}
                    disabled={!hasData}
                  />
                );
              })}
            </div>
          )}
          {/* 品类筛选 */}
          {featherTypes.length > 1 && (
            <div className="flex items-center gap-1.5">
              <span className="text-xs text-text-muted">品类:</span>
              <Chip
                label="全部"
                active={selectedFeatherType === null}
                onClick={() => setSelectedFeatherType(null)}
              />
              {featherTypes.slice(0, 4).map(ft => (
                <Chip
                  key={ft}
                  label={ft}
                  active={selectedFeatherType === ft}
                  onClick={() => setSelectedFeatherType(selectedFeatherType === ft ? null : ft)}
                />
              ))}
            </div>
          )}
        </div>
      </div>

      {/* 统计信息 */}
      <div className="px-5 py-2 bg-bg border-b border-border text-xs text-text-muted flex items-center gap-4">
        {filteredEntries.length > maxRows && !showAll ? (
          <span>展示 {displayEntries.length} 条，共 {filteredEntries.length} 条数据</span>
        ) : (
          <span>共 {filteredEntries.length} 条数据</span>
        )}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="bg-primary/4">
              <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">品种</th>
              <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">规格</th>
              <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">标准</th>
              <th className="px-4 py-3 text-left font-heading font-semibold text-primary text-xs uppercase tracking-wider">综合报价</th>
              <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">来源对比</th>
              <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">涨跌</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(groupedEntries).map(([standard, items]) => (
              <Fragment key={standard}>
                {/* 标准分组标题 */}
                {Object.keys(groupedEntries).length > 1 && (
                  <tr className="bg-bg">
                    <td colSpan={6} className="px-4 py-2 font-heading font-semibold text-text-muted text-xs uppercase tracking-wider">
                      {standard}
                    </td>
                  </tr>
                )}
                {/* 该标准下的数据行 */}
                {items.map((entry) => (
                  <tr key={entry.id} className="border-b border-border last:border-0 hover:bg-primary/4 transition-fast">
                    <td className="px-4 py-3 font-semibold text-text">{entry.category}</td>
                    <td className="px-4 py-3">{entry.spec}</td>
                    <td className="px-4 py-3 text-text-muted text-xs">{entry.standard}</td>
                    <td className="px-4 py-3">
                      <span className="font-bold text-primary text-base">
                        ¥{formatPrice(entry.ourPrice || entry.price)}
                      </span>
                      {entry.sourceCount && entry.sourceCount > 1 && (
                        <span className="text-[10px] text-text-muted ml-1">({entry.sourceCount}源)</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {entry.sourcePrices && Object.keys(entry.sourcePrices).length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {Object.entries(entry.sourcePrices).map(([src, data]) => (
                            <span key={src} className={cn(
                              'text-[10px] px-1.5 py-0.5 rounded font-medium',
                              data.isOutlier ? 'line-through opacity-70' : '',
                              src === 'cn_down' ? 'bg-primary/6 text-primary' :
                              src === 'cfd' ? 'bg-accent/10 text-accent' :
                              'bg-border text-text-secondary'
                            )}>
                              {SOURCE_SHORT_NAMES[src] || src}: ¥{formatPrice(data.unitPrice)}
                              {data.isFallback ? ' 回补' : ''}
                              {data.isOutlier ? ' 异常' : ''}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="text-xs text-text-muted">—</span>
                      )}
                    </td>
                    <td className={cn('px-4 py-3 font-semibold', entry.change > 0 ? 'text-up' : entry.change < 0 ? 'text-down' : 'text-text-muted')}>
                      {formatChange(entry.change)}
                    </td>
                  </tr>
                ))}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>

      {/* 显示更多按钮 */}
      {filteredEntries.length > maxRows && !showAll && (
        <div className="p-4 border-t border-border text-center">
          <button
            onClick={() => setShowAll(true)}
            className="text-sm text-primary font-semibold hover:text-primary-dark transition-fast"
          >
            显示全部 {filteredEntries.length} 条数据
          </button>
        </div>
      )}
    </div>
  );
}
