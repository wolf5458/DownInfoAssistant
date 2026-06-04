// 品类对比页面

import { useEffect, useState } from 'react';
import { CompareChart } from '../components/charts';
import { priceApi } from '../services/api';
import { cn } from '../utils';

// 成品绒标准选项
const STANDARD_OPTIONS = [
  { label: '服装标', code: 'FB' },
  { label: '国标', code: 'GB' },
  { label: '寝具标', code: 'QB' },
  { label: '欧标', code: 'EN' },
  { label: '美标', code: 'US' },
  { label: '日标', code: 'JP' },
];

// 原料选项（与成品绒标准并列）
const RAW_OPTIONS = [
  { label: '原料绒', code: 'RD' },
  { label: '原料毛', code: 'RF' },
];

const CATEGORY_OPTIONS = [
  { label: '白鸭绒', code: 'WD' },
  { label: '灰鸭绒', code: 'GD' },
  { label: '白鹅绒', code: 'WG' },
  { label: '灰鹅绒', code: 'GG' },
];

const SPEC_OPTIONS = [95, 90, 85, 80, 70, 60, 50];

// 原料绒产区列表（来自唐贸数据实际值）
const RAW_REGIONS = ['台前', '广州', '江苏', '贵港'];

interface CompareItem {
  id: string;
  name: string;
  standardCode: string;
  categoryCode: string;
  spec: number;
  enabled: boolean;
  isRaw: boolean;
}

export function ComparePage() {
  const [items, setItems] = useState<CompareItem[]>([]);
  const [chartData, setChartData] = useState<{ name: string; values: number[]; dates: string[] }[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectionMessage, setSelectionMessage] = useState<string | null>(null);

  // 添加对比项
  const addItem = (standardCode: string, categoryCode: string, spec: number, isRaw = false) => {
    const id = isRaw ? `${standardCode}-${categoryCode}-${spec}` : `${standardCode}-${categoryCode}-${spec}`;
    if (items.find(i => i.id === id)) {
      setSelectionMessage('该品种已在对比列表中');
      setTimeout(() => setSelectionMessage(null), 2500);
      return;
    }
    if (items.filter(i => i.enabled).length >= 4) {
      setSelectionMessage('最多同时选择 4 个品种对比');
      setTimeout(() => setSelectionMessage(null), 2500);
      return;
    }

    const standardName = isRaw
      ? (RAW_OPTIONS.find(r => r.code === standardCode)?.label || standardCode)
      : (STANDARD_OPTIONS.find(s => s.code === standardCode)?.label || standardCode);
    const categoryName = isRaw
      ? categoryCode
      : (CATEGORY_OPTIONS.find(c => c.code === categoryCode)?.label || categoryCode);
    const name = isRaw ? `${standardName} ${categoryName}` : `${standardName} ${categoryName} ${spec}%`;

    setItems([...items, { id, name, standardCode, categoryCode, spec, enabled: true, isRaw }]);
    setSelectionMessage(null);
  };

  // 添加成品绒品种
  const addFinishedItem = (standardCode: string, categoryCode: string, spec: number) => {
    addItem(standardCode, categoryCode, spec, false);
  };

  // 添加原料品种
  const addRawItem = (standardCode: string, region: string) => {
    addItem(standardCode, region, 0, true);
  };

  // 移除对比项
  const removeItem = (id: string) => {
    const item = items.find(i => i.id === id);
    if (item?.enabled && items.filter(i => i.enabled).length <= 1) {
      setSelectionMessage('至少保留 1 个品种用于对比');
      setTimeout(() => setSelectionMessage(null), 2500);
      return;
    }
    setItems(items.filter(i => i.id !== id));
  };

  // 切换启用状态
  const toggleItem = (id: string) => {
    const enabledCount = items.filter(i => i.enabled).length;
    const item = items.find(i => i.id === id);

    if (item?.enabled && enabledCount <= 1) {
      setSelectionMessage('至少保留 1 个品种用于对比');
      setTimeout(() => setSelectionMessage(null), 2500);
      return;
    }

    setItems(items.map(i =>
      i.id === id ? { ...i, enabled: !i.enabled } : i
    ));
  };

  // 加载对比数据 — 修复冻结 bug：先清空数据再加载
  useEffect(() => {
    const enabledItems = items.filter(item => item.enabled);
    if (enabledItems.length === 0) {
      setChartData([]);
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);

    async function loadCompareData() {
      try {
        const skus = enabledItems.map(item =>
          `${item.standardCode}-${item.categoryCode}-${item.spec}`
        );

        const compareData = await priceApi.getCompare(skus, 30);

        if (cancelled) return;

        const data: { name: string; values: number[]; dates: string[] }[] = [];
        for (const item of enabledItems) {
          const sku = `${item.standardCode}-${item.categoryCode}-${item.spec}`;
          const itemData = compareData[sku] || [];
          data.push({
            name: item.name,
            values: itemData.map((d: any) => d.unitPrice),
            dates: itemData.map((d: any) => d.date),
          });
        }
        setChartData(data);
      } catch (error) {
        console.error('加载对比数据失败:', error);
        if (!cancelled) {
          setChartData([]);
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    // 先清空图表数据，防止 ECharts 收到冲突数据
    setChartData([]);
    loadCompareData();

    return () => { cancelled = true; };
  }, [items]);

  const enabledItems = items.filter(i => i.enabled);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="font-display text-3xl text-text">品类对比</h1>
        <span className="text-sm text-text-muted">
          已选 {enabledItems.length}/4 个品种
        </span>
      </div>

      {selectionMessage && (
        <div className="bg-primary/10 border border-primary/20 rounded-lg px-4 py-3 text-sm text-primary">
          {selectionMessage}
        </div>
      )}

      {/* 添加品种 */}
      <div className="bg-surface rounded-lg border border-border p-5 shadow-sm">
        <h2 className="font-heading text-sm font-bold text-text mb-3">添加对比品种</h2>
        <div className="flex flex-wrap gap-3 items-center">
          {/* 成品绒标准 */}
          <div className="flex flex-wrap gap-2">
            {STANDARD_OPTIONS.map((opt) => (
              <button
                key={opt.code}
                onClick={() => {
                  const cat = CATEGORY_OPTIONS[0].code;
                  const spec = SPEC_OPTIONS[0];
                  addFinishedItem(opt.code, cat, spec);
                }}
                className="px-3 py-1.5 text-xs rounded-md border border-border text-text-secondary hover:border-primary hover:text-primary transition-fast"
              >
                {opt.label}
              </button>
            ))}
          </div>
          <span className="text-text-muted text-xs">+</span>
          {/* 成品绒品类 */}
          <div className="flex flex-wrap gap-2">
            {CATEGORY_OPTIONS.map((opt) => (
              <button
                key={opt.code}
                onClick={() => {
                  const std = STANDARD_OPTIONS[0].code;
                  const spec = SPEC_OPTIONS[0];
                  addFinishedItem(std, opt.code, spec);
                }}
                className="px-3 py-1.5 text-xs rounded-md border border-border text-text-secondary hover:border-primary hover:text-primary transition-fast"
              >
                {opt.label}
              </button>
            ))}
          </div>
          <span className="text-text-muted text-xs">+</span>
          {/* 成品绒规格 */}
          <div className="flex flex-wrap gap-2">
            {SPEC_OPTIONS.map((s) => (
              <button
                key={s}
                onClick={() => {
                  const std = STANDARD_OPTIONS[0].code;
                  const cat = CATEGORY_OPTIONS[0].code;
                  addFinishedItem(std, cat, s);
                }}
                className="px-3 py-1.5 text-xs rounded-md border border-border text-text-secondary hover:border-primary hover:text-primary transition-fast"
              >
                {s}%
              </button>
            ))}
          </div>
        </div>

        {/* 原料绒/原料毛 并列选项 */}
        <div className="mt-4 pt-4 border-t border-border">
          <p className="text-xs text-text-muted mb-2 font-semibold">原料（与成品绒并列对比）</p>
          <div className="flex flex-wrap gap-3 items-center">
            <div className="flex flex-wrap gap-2">
              {RAW_OPTIONS.map((opt) => (
                <button
                  key={opt.code}
                  onClick={() => {
                    const region = RAW_REGIONS[0];
                    addRawItem(opt.code, region);
                  }}
                  className="px-3 py-1.5 text-xs rounded-md border border-accent/40 text-accent hover:border-accent hover:bg-accent/5 transition-fast"
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <span className="text-text-muted text-xs">+</span>
            <div className="flex flex-wrap gap-2">
              {RAW_REGIONS.map((region) => (
                <button
                  key={region}
                  onClick={() => {
                    const std = RAW_OPTIONS[0].code;
                    addRawItem(std, region);
                  }}
                  className="px-3 py-1.5 text-xs rounded-md border border-accent/40 text-accent hover:border-accent hover:bg-accent/5 transition-fast"
                >
                  {region}
                </button>
              ))}
            </div>
          </div>
        </div>

        <p className="text-xs text-text-muted mt-3">
          成品绒：依次点击标准、品类、规格按钮添加。原料：点击原料类型 + 产区添加。已添加的品种可在下方管理。
        </p>
      </div>

      {/* 已选品种管理 */}
      {items.length > 0 && (
        <div className="bg-surface rounded-lg border border-border p-5 shadow-sm">
          <h2 className="font-heading text-sm font-bold text-text mb-3">
            已添加品种 ({items.length})
          </h2>
          <div className="flex flex-wrap gap-2">
            {items.map((item) => (
              <div
                key={item.id}
                className={cn(
                  "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs border transition-fast cursor-pointer",
                  item.enabled
                    ? item.isRaw
                      ? "bg-accent/10 border-accent/30 text-accent"
                      : "bg-primary/10 border-primary/30 text-primary"
                    : "bg-bg border-border text-text-muted line-through"
                )}
                onClick={() => toggleItem(item.id)}
              >
                <span>{item.name}</span>
                {item.isRaw && <span className="text-[10px] opacity-70">原料</span>}
                <button
                  onClick={(e) => { e.stopPropagation(); removeItem(item.id); }}
                  className="ml-1 text-text-muted hover:text-accent transition-fast"
                >
                  ×
                </button>
              </div>
            ))}
          </div>
          <p className="text-xs text-text-muted mt-2">点击品种切换显示/隐藏，点击 × 移除</p>
        </div>
      )}

      {/* 对比图表 */}
      <div className="bg-surface rounded-lg border border-border p-6 shadow-sm">
        <h2 className="font-heading text-lg font-bold text-text mb-4">
          价格走势对比 <span className="text-sm font-normal text-text-muted">(综合报价)</span>
        </h2>
        {loading ? (
          <div className="h-[400px] flex items-center justify-center">
            <div className="animate-pulse text-text-muted">加载中...</div>
          </div>
        ) : chartData.length > 0 ? (
          <div className="h-[400px]">
            <CompareChart data={chartData} height={400} />
          </div>
        ) : (
          <div className="h-[200px] flex items-center justify-center text-text-muted">
            请在上方添加品种进行对比
          </div>
        )}
      </div>

      {/* 对比表格 */}
      {enabledItems.length > 0 && (
        <div className="bg-surface rounded-lg border border-border overflow-hidden shadow-sm">
          <div className="p-5 border-b border-border">
            <h2 className="font-heading text-lg font-bold text-text">价格对比明细</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="bg-primary/4">
                  <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">品种</th>
                  <th className="px-4 py-3 text-left font-heading font-semibold text-primary text-xs uppercase tracking-wider">综合报价</th>
                  <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">30日涨跌</th>
                  <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">同比</th>
                </tr>
              </thead>
              <tbody>
                {enabledItems.map((item) => {
                  const chartItem = chartData.find(d => d.name === item.name);
                  const currentPrice = chartItem?.values[chartItem.values.length - 1] || 0;
                  const firstPrice = chartItem?.values[0] || 0;
                  const change = firstPrice > 0 ? ((currentPrice - firstPrice) / firstPrice * 100) : 0;

                  return (
                    <tr key={item.id} className="border-b border-border last:border-0 hover:bg-primary/4 transition-fast">
                      <td className="px-4 py-3 font-semibold text-text">{item.name}</td>
                      <td className="px-4 py-3 font-bold text-primary">¥{currentPrice.toFixed(2)}</td>
                      <td className={`px-4 py-3 font-semibold ${change > 0 ? 'text-up' : change < 0 ? 'text-down' : 'text-text-muted'}`}>
                        {change > 0 ? '+' : ''}{change.toFixed(2)}%
                      </td>
                      <td className="px-4 py-3 text-text-muted">--</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
