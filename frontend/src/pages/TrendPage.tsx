// 价格走势页面

import { useEffect, useState } from 'react';
import { TrendChart } from '../components/charts';
import { Chip } from '../components/price';
import { localDataApi } from '../services/api';

// 品类名称到代码的映射
const categoryCodeMap: Record<string, string> = {
  '白鸭绒': 'WD',
  '灰鸭绒': 'GD',
  '白鹅绒': 'WG',
  '灰鹅绒': 'GG',
};

// 标准代码映射
const standardCodeMap: Record<string, string> = {
  '服装标': 'FB',
  '国标': 'GB',
  '寝具标': 'QB',
  '欧标': 'EN',
  '美标': 'US',
  '日标': 'JP',
};

const standardOptions = [
  { label: '服装标', value: '服装标' },
  { label: '国标', value: '国标' },
  { label: '寝具标', value: '寝具标' },
  { label: '欧标', value: '欧标' },
  { label: '美标', value: '美标' },
  { label: '日标', value: '日标' },
];

const categoryOptions = [
  { label: '白鸭绒', value: '白鸭绒' },
  { label: '灰鸭绒', value: '灰鸭绒' },
  { label: '白鹅绒', value: '白鹅绒' },
  { label: '灰鹅绒', value: '灰鹅绒' },
];

// 全规格选项（包含95%和欧标100%）
const specOptions = [
  { label: '100%', value: 100 },  // 欧标清水绒
  { label: '95%', value: 95 },
  { label: '90%', value: 90 },
  { label: '85%', value: 85 },
  { label: '80%', value: 80 },
  { label: '70%', value: 70 },
  { label: '60%', value: 60 },
  { label: '50%', value: 50 },
];

const periodOptions = [
  { label: '7天', value: 7 },
  { label: '30天', value: 30 },
  { label: '90天', value: 90 },
  { label: '180天', value: 180 },
];

export function TrendPage() {
  const [standard, setStandard] = useState('服装标');
  const [category, setCategory] = useState('白鸭绒');
  const [spec, setSpec] = useState(90);
  const [period, setPeriod] = useState(30);
  const [trendData, setTrendData] = useState<{ date: string; price: number }[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadTrendData() {
      setLoading(true);
      try {
        // 使用 localDataApi.loadTrend 加载趋势数据
        const featherType = categoryCodeMap[category] || 'WD';
        const standardCode = standardCodeMap[standard] || 'FB';
        const data = await localDataApi.loadTrend(standardCode, featherType, spec, period);

        if (data.length > 0) {
          setTrendData(data.map(d => ({ date: d.date, price: d.unitPrice })));
        } else {
          // 回退到模拟数据
          setTrendData(generateMockTrendData(period));
        }
      } catch (error) {
        console.error('加载趋势数据失败:', error);
        setTrendData(generateMockTrendData(period));
      } finally {
        setLoading(false);
      }
    }

    loadTrendData();
  }, [standard, category, spec, period]);

  function generateMockTrendData(days: number): { date: string; price: number }[] {
    const data = [];
    const basePrice = category.includes('鹅绒') ? 900 : 450;
    const today = new Date();

    for (let i = days; i >= 0; i--) {
      const date = new Date(today);
      date.setDate(date.getDate() - i);
      const randomChange = (Math.random() - 0.48) * basePrice * 0.02;
      const price = basePrice + randomChange + (days - i) * basePrice * 0.001;
      data.push({
        date: date.toISOString().split('T')[0],
        price: Math.round(price * 100) / 100
      });
    }
    return data;
  }

  // 统计信息
  const currentPrice = trendData.length > 0 ? trendData[trendData.length - 1].price : 0;
  const firstPrice = trendData.length > 0 ? trendData[0].price : 0;
  const priceChange = currentPrice - firstPrice;
  const priceChangePercent = firstPrice > 0 ? (priceChange / firstPrice) * 100 : 0;
  const maxPrice = Math.max(...trendData.map(d => d.price));
  const minPrice = Math.min(...trendData.map(d => d.price));

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="font-display text-3xl text-text">价格走势</h1>
        <span className="text-sm text-text-muted">我们的报价趋势</span>
      </div>

      {/* 筛选器 */}
      <div className="flex flex-wrap gap-4 items-center">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-text-muted font-medium">标准</span>
          {standardOptions.map((opt) => (
            <Chip
              key={opt.value}
              label={opt.label}
              active={standard === opt.value}
              onClick={() => setStandard(opt.value)}
            />
          ))}
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-text-muted font-medium">品种</span>
          {categoryOptions.map((opt) => (
            <Chip
              key={opt.value}
              label={opt.label}
              active={category === opt.value}
              onClick={() => setCategory(opt.value)}
            />
          ))}
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-text-muted font-medium">规格</span>
          {specOptions.map((opt) => (
            <Chip
              key={opt.value}
              label={opt.label}
              active={spec === opt.value}
              onClick={() => setSpec(opt.value)}
            />
          ))}
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-text-muted font-medium">周期</span>
          {periodOptions.map((opt) => (
            <Chip
              key={opt.value}
              label={opt.label}
              active={period === opt.value}
              onClick={() => setPeriod(opt.value)}
            />
          ))}
        </div>
      </div>

      {/* 统计卡片 */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-gradient-to-br from-primary/5 to-primary/10 rounded-lg border border-primary/20 p-4 shadow-sm">
          <div className="text-xs text-text-muted mb-1">当前价格</div>
          <div className="font-display text-2xl text-primary font-bold">¥{currentPrice.toFixed(2)}</div>
          <div className="text-xs text-text-muted mt-1">我们的报价</div>
        </div>
        <div className="bg-surface rounded-lg border border-border p-4 shadow-sm">
          <div className="text-xs text-text-muted mb-1">区间涨跌</div>
          <div className={`font-display text-2xl ${priceChange > 0 ? 'text-up' : priceChange < 0 ? 'text-down' : 'text-text-muted'}`}>
            {priceChange > 0 ? '+' : ''}{priceChangePercent.toFixed(2)}%
          </div>
        </div>
        <div className="bg-surface rounded-lg border border-border p-4 shadow-sm">
          <div className="text-xs text-text-muted mb-1">区间最高</div>
          <div className="font-display text-2xl text-text">¥{maxPrice.toFixed(2)}</div>
        </div>
        <div className="bg-surface rounded-lg border border-border p-4 shadow-sm">
          <div className="text-xs text-text-muted mb-1">区间最低</div>
          <div className="font-display text-2xl text-text">¥{minPrice.toFixed(2)}</div>
        </div>
      </div>

      {/* 趋势图 */}
      <div className="bg-surface rounded-lg border border-border p-6 shadow-sm">
        <h2 className="font-heading text-lg font-bold text-text mb-4">
          {standard} · {category} {spec}% · 近{period}天走势
        </h2>
        {loading ? (
          <div className="h-[400px] flex items-center justify-center">
            <div className="animate-pulse text-text-muted">加载中...</div>
          </div>
        ) : (
          <div className="h-[400px]">
            <TrendChart data={trendData} height={400} />
          </div>
        )}
      </div>
    </div>
  );
}
