// 品类对比页面

import { useEffect, useState, useMemo } from 'react';
import { CompareChart } from '../components/charts';
import { priceApi, STANDARD_NAMES, FEATHER_TYPE_NAMES } from '../services/api';
import { cn } from '../utils';

// 成品绒标准选项（按推荐顺序）
const STANDARD_ORDER = ['FB', 'GB', 'QB', 'EN', 'US', 'JP'] as const;

// 品类选项（按推荐顺序）
const CATEGORY_ORDER = ['WD', 'GD', 'WG', 'GG'] as const;

// 原料类型选项
const RAW_TYPE_OPTIONS = [
  { label: '原料绒', code: 'RD' },
  { label: '原料毛', code: 'RF' },
];

// 最大可添加品种数
const MAX_ITEMS = 6;

// 默认选项（当 API 不可用时使用）
const DEFAULT_OPTIONS = {
  standards: {
    FB: { WD: [95, 90, 85, 80, 70, 60, 50], GD: [95, 90, 85, 80, 70, 60, 50], WG: [95, 90, 85, 80, 70, 60, 50], GG: [95, 90, 85, 80, 70, 60, 50] },
    GB: { WD: [95, 90, 80, 70], GD: [95, 90, 80, 70], WG: [95, 90, 80, 70], GG: [95, 90, 80, 70] },
    QB: { WD: [95, 90, 80, 70], GD: [95, 90, 80, 70], WG: [95, 90, 80, 70], GG: [95, 90, 80, 70] },
    EN: { WD: [100, 95, 90, 80, 70, 60, 50], GD: [100, 95, 90, 80, 70, 60, 50], WG: [100, 95, 90, 80, 70, 60, 50], GG: [100, 95, 90, 80, 70, 60, 50] },
    US: { WD: [95, 90, 85, 80, 70, 60, 50], GD: [95, 90, 85, 80, 70, 60, 50], WG: [95, 90, 85, 80, 70, 60, 50], GG: [95, 90, 85, 80, 70, 60, 50] },
    JP: { WD: [95, 90, 85, 80, 70, 60, 50], GD: [95, 90, 85, 80, 70, 60, 50], WG: [95, 90, 85, 80, 70, 60, 50], GG: [95, 90, 85, 80, 70, 60, 50] },
  },
  rawMaterials: {
    RD: ['台前', '贵港'],      // 原料绒：台前、贵港
    RF: ['山东', '广东', '徐州'],  // 原料毛：山东、广东、徐州
  },
};

interface CompareItem {
  id: string;
  name: string;
  standardCode: string;
  categoryCode: string;
  spec: number;
  enabled: boolean;
  isRaw: boolean;
}

// API 返回的选项数据类型
interface PriceOptions {
  standards: Record<string, Record<string, number[]>>;  // standard -> featherType -> specs
  rawMaterials: Record<string, string[]>;  // rawType -> regions
  standardNames: Record<string, string>;
  featherTypeNames: Record<string, string>;
}

export function ComparePage() {
  const [items, setItems] = useState<CompareItem[]>([]);
  const [chartData, setChartData] = useState<{ name: string; values: number[]; dates: string[] }[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectionMessage, setSelectionMessage] = useState<string | null>(null);

  // 选项数据（优先从 API 加载，失败则使用默认值）
  const [options, setOptions] = useState<PriceOptions | null>(null);

  // 成品绒选择状态 - 立即设置默认值
  const [finishedSel, setFinishedSel] = useState<{
    standard: string | null;
    category: string | null;
    spec: number | null;
  }>({
    standard: 'FB',
    category: 'WD',
    spec: 90,
  });

  // 原料选择状态 - 立即设置默认值
  const [rawSel, setRawSel] = useState<{
    type: string | null;
    region: string | null;
  }>({
    type: 'RD',
    region: '台前',
  });

  // 加载选项数据（异步，不阻塞初始渲染）
  useEffect(() => {
    async function loadOptions() {
      try {
        const data = await priceApi.getOptions();
        setOptions(data);
      } catch (error) {
        console.warn('加载选项失败，使用默认值:', error);
        // 使用默认选项
        setOptions({
          standards: DEFAULT_OPTIONS.standards,
          rawMaterials: DEFAULT_OPTIONS.rawMaterials,
          standardNames: STANDARD_NAMES,
          featherTypeNames: FEATHER_TYPE_NAMES,
        });
      }
    }
    loadOptions();
  }, []);

  // 根据当前选择计算可用选项（使用 API 数据或默认值）
  const effectiveStandards = options?.standards || DEFAULT_OPTIONS.standards;
  const effectiveRawMaterials = options?.rawMaterials || DEFAULT_OPTIONS.rawMaterials;

  const availableCategories = useMemo(() => {
    if (!finishedSel.standard) return [];
    const cats = (effectiveStandards as Record<string, Record<string, number[]>>)[finishedSel.standard];
    return cats ? Object.keys(cats) : [];
  }, [effectiveStandards, finishedSel.standard]);

  const availableSpecs = useMemo(() => {
    if (!finishedSel.standard || !finishedSel.category) return [];
    const specs = (effectiveStandards as Record<string, Record<string, number[]>>)[finishedSel.standard]?.[finishedSel.category];
    return specs || [];
  }, [effectiveStandards, finishedSel.standard, finishedSel.category]);

  const availableRegions = useMemo(() => {
    if (!rawSel.type) return [];
    return (effectiveRawMaterials as Record<string, string[]>)[rawSel.type] || [];
  }, [effectiveRawMaterials, rawSel.type]);

  // 当标准改变时，自动选择第一个可用的品类
  useEffect(() => {
    if (finishedSel.standard && availableCategories.length > 0) {
      const currentCategoryValid = availableCategories.includes(finishedSel.category || '');
      if (!currentCategoryValid) {
        setFinishedSel(prev => ({
          ...prev,
          category: availableCategories[0],
          spec: null,
        }));
      }
    }
  }, [finishedSel.standard, availableCategories]);

  // 当品类改变时，自动选择第一个可用的规格
  useEffect(() => {
    if (finishedSel.category && availableSpecs.length > 0) {
      const currentSpecValid = availableSpecs.includes(finishedSel.spec || 0);
      if (!currentSpecValid) {
        setFinishedSel(prev => ({
          ...prev,
          spec: availableSpecs[0],
        }));
      }
    }
  }, [finishedSel.category, availableSpecs]);

  // 当原料类型改变时，自动选择第一个可用的产区
  useEffect(() => {
    if (rawSel.type && availableRegions.length > 0) {
      const currentRegionValid = availableRegions.includes(rawSel.region || '');
      if (!currentRegionValid) {
        setRawSel({ type: rawSel.type, region: availableRegions[0] });
      }
    }
  }, [rawSel.type, availableRegions]);

  // 检查成品绒是否已完整选择
  const isFinishedComplete = finishedSel.standard && finishedSel.category && finishedSel.spec;

  // 检查原料是否已完整选择
  const isRawComplete = rawSel.type && rawSel.region;

  // 添加对比项
  const addItem = (standardCode: string, categoryCode: string, spec: number, isRaw = false) => {
    const id = isRaw ? `${standardCode}-${categoryCode}` : `${standardCode}-${categoryCode}-${spec}`;
    if (items.find(i => i.id === id)) {
      setSelectionMessage('该品种已在对比列表中');
      setTimeout(() => setSelectionMessage(null), 2500);
      return;
    }
    if (items.filter(i => i.enabled).length >= MAX_ITEMS) {
      setSelectionMessage(`最多同时选择 ${MAX_ITEMS} 个品种对比`);
      setTimeout(() => setSelectionMessage(null), 2500);
      return;
    }

    const standardName = isRaw
      ? (RAW_TYPE_OPTIONS.find(r => r.code === standardCode)?.label || standardCode)
      : (STANDARD_NAMES[standardCode] || standardCode);
    const categoryName = isRaw
      ? categoryCode
      : (FEATHER_TYPE_NAMES[categoryCode] || categoryCode);
    const name = isRaw ? `${standardName} ${categoryName}` : `${standardName} ${categoryName} ${spec}%`;

    setItems([...items, { id, name, standardCode, categoryCode, spec, enabled: true, isRaw }]);
    setSelectionMessage(null);
  };

  // 添加已选中的成品绒
  const addFinishedSelection = () => {
    if (!isFinishedComplete) return;
    addItem(finishedSel.standard!, finishedSel.category!, finishedSel.spec!, false);
  };

  // 添加已选中的原料
  const addRawSelection = () => {
    if (!isRawComplete) return;
    addItem(rawSel.type!, rawSel.region!, 0, true);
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

  // 加载对比数据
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
          已选 {enabledItems.length}/{MAX_ITEMS} 个品种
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

        {/* 成品绒选择 */}
        <div className="space-y-3">
          {/* 标准选择 */}
          <div>
            <p className="text-xs text-text-muted mb-1.5 font-semibold">1. 选择标准</p>
            <div className="flex flex-wrap gap-2">
              {STANDARD_ORDER.map((code) => {
                const hasData = effectiveStandards[code];
                const label = STANDARD_NAMES[code] || code;
                return (
                  <button
                    key={code}
                    onClick={() => hasData && setFinishedSel(prev => ({ ...prev, standard: code }))}
                    disabled={!hasData}
                    className={cn(
                      "px-3 py-1.5 text-xs rounded-md border transition-fast",
                      finishedSel.standard === code
                        ? "border-primary bg-primary text-white font-semibold shadow-sm"
                        : hasData
                          ? "border-border text-text-secondary hover:border-primary hover:text-primary"
                          : "border-border/50 text-text-muted/40 cursor-not-allowed bg-bg"
                    )}
                  >
                    {label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* 品类选择 */}
          <div>
            <p className="text-xs text-text-muted mb-1.5 font-semibold">2. 选择品类</p>
            <div className="flex flex-wrap gap-2">
              {CATEGORY_ORDER.map((code) => {
                const isAvailable = availableCategories.includes(code);
                const label = FEATHER_TYPE_NAMES[code] || code;
                return (
                  <button
                    key={code}
                    onClick={() => isAvailable && setFinishedSel(prev => ({ ...prev, category: code }))}
                    disabled={!isAvailable}
                    className={cn(
                      "px-3 py-1.5 text-xs rounded-md border transition-fast",
                      finishedSel.category === code
                        ? "border-primary bg-primary text-white font-semibold shadow-sm"
                        : isAvailable
                          ? "border-border text-text-secondary hover:border-primary hover:text-primary"
                          : "border-border/50 text-text-muted/40 cursor-not-allowed bg-bg"
                    )}
                  >
                    {label}
                  </button>
                );
              })}
            </div>
            {!finishedSel.standard && (
              <p className="text-xs text-text-muted mt-1">请先选择标准</p>
            )}
          </div>

          {/* 规格选择 */}
          <div>
            <p className="text-xs text-text-muted mb-1.5 font-semibold">3. 选择规格</p>
            <div className="flex flex-wrap gap-2">
              {availableSpecs.map((s) => (
                <button
                  key={s}
                  onClick={() => setFinishedSel(prev => ({ ...prev, spec: s }))}
                  className={cn(
                    "px-3 py-1.5 text-xs rounded-md border transition-fast",
                    finishedSel.spec === s
                      ? "border-primary bg-primary text-white font-semibold shadow-sm"
                      : "border-border text-text-secondary hover:border-primary hover:text-primary"
                  )}
                >
                  {s}%
                </button>
              ))}
            </div>
            {!finishedSel.category && (
              <p className="text-xs text-text-muted mt-1">请先选择品类</p>
            )}
            {finishedSel.category && availableSpecs.length === 0 && (
              <p className="text-xs text-text-muted mt-1">该品类暂无规格数据</p>
            )}
          </div>

          {/* 添加按钮 */}
          <div className="flex items-center gap-3 pt-2">
            <button
              onClick={addFinishedSelection}
              disabled={!isFinishedComplete}
              className={cn(
                "px-4 py-2 text-sm font-semibold rounded-md transition-fast",
                isFinishedComplete
                  ? "bg-primary text-white hover:bg-primary-dark shadow-sm"
                  : "bg-border text-text-muted cursor-not-allowed"
              )}
            >
              添加成品绒
            </button>
            {isFinishedComplete && (
              <span className="text-xs text-text-muted">
                将添加: {STANDARD_NAMES[finishedSel.standard!]} {FEATHER_TYPE_NAMES[finishedSel.category!]} {finishedSel.spec}%
              </span>
            )}
          </div>
        </div>

        {/* 原料绒/原料毛 并列选项 */}
        <div className="mt-5 pt-4 border-t border-border">
          <p className="text-xs text-text-muted mb-3 font-semibold">原料（与成品绒并列对比）</p>
          <div className="space-y-3">
            {/* 原料类型选择 */}
            <div>
              <p className="text-xs text-text-muted mb-1.5 font-semibold">1. 选择原料类型</p>
              <div className="flex flex-wrap gap-2">
                {RAW_TYPE_OPTIONS.map((opt) => {
                  const hasData = ((effectiveRawMaterials as Record<string, string[]>)[opt.code]?.length || 0) > 0;
                  return (
                    <button
                      key={opt.code}
                      onClick={() => hasData && setRawSel(prev => ({ ...prev, type: opt.code }))}
                      disabled={!hasData}
                      className={cn(
                        "px-3 py-1.5 text-xs rounded-md border transition-fast",
                        rawSel.type === opt.code
                          ? "border-accent bg-accent text-white font-semibold shadow-sm"
                          : hasData
                            ? "border-accent/40 text-accent hover:border-accent hover:bg-accent/10"
                            : "border-border/50 text-text-muted/40 cursor-not-allowed bg-bg"
                      )}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* 产区选择 */}
            <div>
              <p className="text-xs text-text-muted mb-1.5 font-semibold">2. 选择产区</p>
              <div className="flex flex-wrap gap-2">
                {availableRegions.map((region) => (
                  <button
                    key={region}
                    onClick={() => setRawSel(prev => ({ ...prev, region }))}
                    className={cn(
                      "px-3 py-1.5 text-xs rounded-md border transition-fast",
                      rawSel.region === region
                        ? "border-accent bg-accent text-white font-semibold shadow-sm"
                        : "border-accent/40 text-accent hover:border-accent hover:bg-accent/10"
                    )}
                  >
                    {region}
                  </button>
                ))}
              </div>
              {!rawSel.type && (
                <p className="text-xs text-text-muted mt-1">请先选择原料类型</p>
              )}
              {rawSel.type && availableRegions.length === 0 && (
                <p className="text-xs text-text-muted mt-1">该原料类型暂无产区数据</p>
              )}
            </div>

            {/* 添加按钮 */}
            <div className="flex items-center gap-3 pt-2">
              <button
                onClick={addRawSelection}
                disabled={!isRawComplete}
                className={cn(
                  "px-4 py-2 text-sm font-semibold rounded-md transition-fast",
                  isRawComplete
                    ? "bg-accent text-white hover:opacity-90 shadow-sm"
                    : "bg-border text-text-muted cursor-not-allowed"
                )}
              >
                添加原料
              </button>
              {isRawComplete && (
                <span className="text-xs text-text-muted">
                  将添加: {RAW_TYPE_OPTIONS.find(r => r.code === rawSel.type)?.label} {rawSel.region}
                </span>
              )}
            </div>
          </div>
        </div>

        <p className="text-xs text-text-muted mt-4 pt-3 border-t border-border">
          依次选择标准、品类、规格后点击"添加"按钮。灰色选项表示暂无数据。最多可添加 {MAX_ITEMS} 个品种进行对比。
        </p>
      </div>

      {/* 已选品种管理 */}
      {items.length > 0 && (
        <div className="bg-surface rounded-lg border border-border p-5 shadow-sm">
          <h2 className="font-heading text-sm font-bold text-text mb-3">
            已添加品种 ({items.length}/{MAX_ITEMS})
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
