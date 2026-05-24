// 品类对比页面

import { useEffect, useState } from 'react';
import { CompareChart } from '../components/charts';
import { Chip } from '../components/price';
import { localDataApi, generateSku } from '../services/api';

interface CompareItem {
  id: string;
  name: string;
  standard: string;
  standardCode: string;
  category: string;
  spec: number;
  enabled: boolean;
}

// 品类代码映射
const categoryCodeMap: Record<string, string> = {
  '白鸭绒': 'WD',
  '灰鸭绒': 'GD',
  '白鹅绒': 'WG',
  '灰鹅绒': 'GG',
};

// 全规格选项
const specOptions = [100, 95, 90, 85, 80, 70, 60, 50];

// 默认选中的对比项
const defaultItems: CompareItem[] = [
  { id: 'FB-WD-90', name: '服装标 白鸭绒 90%', standard: '服装标', standardCode: 'FB', category: 'WD', spec: 90, enabled: true },
  { id: 'FB-WD-80', name: '服装标 白鸭绒 80%', standard: '服装标', standardCode: 'FB', category: 'WD', spec: 80, enabled: false },
  { id: 'FB-WG-90', name: '服装标 白鹅绒 90%', standard: '服装标', standardCode: 'FB', category: 'WG', spec: 90, enabled: true },
  { id: 'FB-GD-90', name: '服装标 灰鸭绒 90%', standard: '服装标', standardCode: 'FB', category: 'GD', spec: 90, enabled: false },
  { id: 'FB-GG-90', name: '服装标 灰鹅绒 90%', standard: '服装标', standardCode: 'FB', category: 'GG', spec: 90, enabled: false },
  { id: 'EN-WD-100', name: '欧标 白鸭绒 100%', standard: '欧标', standardCode: 'EN', category: 'WD', spec: 100, enabled: false },
  { id: 'FB-WD-95', name: '服装标 白鸭绒 95%', standard: '服装标', standardCode: 'FB', category: 'WD', spec: 95, enabled: false },
];

export function ComparePage() {
  const [items, setItems] = useState<CompareItem[]>(defaultItems);
  const [chartData, setChartData] = useState<{ name: string; values: number[]; dates: string[] }[]>([]);
  const [loading, setLoading] = useState(true);
  const [filterStandard, setFilterStandard] = useState<string | null>(null);
  const [filterCategory, setFilterCategory] = useState<string | null>(null);
  const [filterSpec, setFilterSpec] = useState<number | null>(null);

  useEffect(() => {
    async function loadCompareData() {
      setLoading(true);
      try {
        const knownDates = [
          '2026-05-23', '2026-05-22', '2026-05-21', '2026-05-20', '2026-05-19',
          '2026-05-18', '2026-05-17', '2026-05-16', '2026-05-15', '2026-05-12',
          '2026-05-10', '2026-05-08', '2026-05-05', '2026-04-28', '2026-04-25',
          '2026-04-20', '2026-03-23', '2026-03-20', '2026-03-13', '2026-03-12',
        ];

        const enabledItems = items.filter(item => item.enabled);
        const data: { name: string; values: number[]; dates: string[] }[] = [];
        const validDates: string[] = [];

        // 收集所有日期的数据
        for (const dateStr of knownDates) {
          const fileData = await localDataApi.loadPriceData(dateStr);
          if (fileData && Object.keys(fileData.entries).length > 0) {
            validDates.push(dateStr);
          }
        }

        // 为每个启用的品种收集价格数据
        for (const item of enabledItems) {
          const values: number[] = [];

          for (const dateStr of validDates) {
            const fileData = await localDataApi.loadPriceData(dateStr);
            if (fileData) {
              const sku = generateSku(item.standardCode, item.category, item.spec);
              const entry = fileData.entries[sku];
              if (entry) {
                // 优先使用 ourPrice
                values.push(entry.ourPrice || entry.unitPrice || 0);
              } else {
                values.push(0);
              }
            }
          }

          data.push({ name: item.name, values, dates: validDates });
        }

        if (data.length > 0 && validDates.length > 0) {
          setChartData(data);
        } else {
          // 回退到模拟数据
          setChartData(generateMockCompareData(enabledItems));
        }
      } catch (error) {
        console.error('加载对比数据失败:', error);
        setChartData(generateMockCompareData(items.filter(i => i.enabled)));
      } finally {
        setLoading(false);
      }
    }

    loadCompareData();
  }, [items]);

  function generateMockCompareData(enabledItems: CompareItem[]): { name: string; values: number[]; dates: string[] }[] {
    const dates = ['02-03', '02-10', '02-17', '02-24', '03-03', '03-10', '03-17', '03-23'];
    return enabledItems.map(item => ({
      name: item.name,
      values: dates.map(() => {
        const basePrice = item.category === 'WG' || item.category === 'GG' ? 900 : 450;
        return Math.round((basePrice + (Math.random() - 0.5) * basePrice * 0.1) * 100) / 100;
      }),
      dates
    }));
  }

  function toggleItem(id: string) {
    const enabledCount = items.filter(i => i.enabled).length;
    const item = items.find(i => i.id === id);

    if (item?.enabled && enabledCount <= 1) return; // 至少保留一个
    if (!item?.enabled && enabledCount >= 4) return; // 最多4个

    setItems(items.map(i =>
      i.id === id ? { ...i, enabled: !i.enabled } : i
    ));
  }

  // 筛选后的品种列表
  const filteredItems = items.filter(item => {
    if (filterStandard && item.standard !== filterStandard) return false;
    if (filterCategory && item.category !== categoryCodeMap[filterCategory]) return false;
    if (filterSpec && item.spec !== filterSpec) return false;
    return true;
  });

  const enabledItems = items.filter(i => i.enabled);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="font-display text-3xl text-text">品类对比</h1>
        <span className="text-sm text-text-muted">
          已选 {enabledItems.length}/4 个品种
        </span>
      </div>

      {/* 筛选器 */}
      <div className="flex flex-wrap gap-4 items-center">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-text-muted font-medium">标准</span>
          <Chip label="全部" active={filterStandard === null} onClick={() => setFilterStandard(null)} />
          {['服装标', '国标', '欧标', '美标', '日标'].map((s) => (
            <Chip key={s} label={s} active={filterStandard === s} onClick={() => setFilterStandard(s)} />
          ))}
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-text-muted font-medium">品类</span>
          <Chip label="全部" active={filterCategory === null} onClick={() => setFilterCategory(null)} />
          {['白鸭绒', '灰鸭绒', '白鹅绒', '灰鹅绒'].map((c) => (
            <Chip key={c} label={c} active={filterCategory === c} onClick={() => setFilterCategory(c)} />
          ))}
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-text-muted font-medium">规格</span>
          <Chip label="全部" active={filterSpec === null} onClick={() => setFilterSpec(null)} />
          {specOptions.slice(0, 5).map((s) => (
            <Chip key={s} label={`${s}%`} active={filterSpec === s} onClick={() => setFilterSpec(s)} />
          ))}
        </div>
      </div>

      {/* 品种选择 */}
      <div className="flex flex-wrap gap-2">
        {filteredItems.map((item) => (
          <Chip
            key={item.id}
            label={item.name}
            active={item.enabled}
            onClick={() => toggleItem(item.id)}
          />
        ))}
      </div>

      {/* 对比图表 */}
      <div className="bg-surface rounded-lg border border-border p-6 shadow-sm">
        <h2 className="font-heading text-lg font-bold text-text mb-4">
          价格走势对比 <span className="text-sm font-normal text-text-muted">(我们的报价)</span>
        </h2>
        {loading ? (
          <div className="h-[400px] flex items-center justify-center">
            <div className="animate-pulse text-text-muted">加载中...</div>
          </div>
        ) : (
          <div className="h-[400px]">
            <CompareChart data={chartData} height={400} />
          </div>
        )}
      </div>

      {/* 对比表格 */}
      <div className="bg-surface rounded-lg border border-border overflow-hidden shadow-sm">
        <div className="p-5 border-b border-border">
          <h2 className="font-heading text-lg font-bold text-text">价格对比明细</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="bg-primary/4">
                <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">品种</th>
                <th className="px-4 py-3 text-left font-heading font-semibold text-primary text-xs uppercase tracking-wider">我们的报价</th>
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
    </div>
  );
}
