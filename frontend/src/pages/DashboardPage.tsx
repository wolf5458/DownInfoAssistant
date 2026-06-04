// Dashboard 行情总览页面

import { useEffect, useState } from 'react';
import { OurPriceCard, PriceCard, DataTable } from '../components/price';
import { NewsCard } from '../components/news';
import { TrendChart } from '../components/charts';
import {
  priceApi,
  marketApi,
  FEATHER_TYPE_NAMES,
  STANDARD_NAMES,
  type MarketEvent,
  type MarketJudgement,
  type UnifiedPriceEntry,
} from '../services/api';
import type { PriceEntry } from '../types';
import { cn, formatPrice, formatChange } from '../utils';

// 数据源简称映射（兼容长名 / 简称 / 英文 ID）
const SOURCE_SHORT: Record<string, string> = {
  cn_down: '羽金',
  cfd: '中羽',
  downmall: '唐贸',
  '羽绒金网': '羽金',
  '中国羽绒信息网': '中羽',
  '唐贸羽绒城': '唐贸',
};

// 价格快照数据（增强版，支持我们的报价）
interface PriceSnapshot {
  label: string;
  price: number;
  change: number;
  changePercent: number;
  // 我们的报价字段
  ourPrice?: number;
  algorithm?: string;
  sourceCount?: number;
  sourcePrices?: UnifiedPriceEntry['sourcePrices'];
}

export function DashboardPage() {
  // 状态
  const [loading, setLoading] = useState(true);
  const [priceDate, setPriceDate] = useState<string>('');
  const [dataSources, setDataSources] = useState<string[]>([]);
  const [qualityScore, setQualityScore] = useState<number>(0);
  const [priceCards, setPriceCards] = useState<PriceSnapshot[]>([]);
  const [allDuckCards, setAllDuckCards] = useState<PriceSnapshot[]>([]);
  const [allGooseCards, setAllGooseCards] = useState<PriceSnapshot[]>([]);
  const [tableEntries, setTableEntries] = useState<PriceEntry[]>([]);
  const [rawDownEntries, setRawDownEntries] = useState<PriceEntry[]>([]);
  const [rawFeatherEntries, setRawFeatherEntries] = useState<PriceEntry[]>([]);
  const [trendData, setTrendData] = useState<{ date: string; price: number }[]>([]);
  const [marketJudgement, setMarketJudgement] = useState<MarketJudgement | null>(null);
  const [marketEvents, setMarketEvents] = useState<MarketEvent[]>([]);
  const [overviewLoading, setOverviewLoading] = useState(true);

  // 首页卡片类型切换：鸭绒 vs 鹅绒
  const [cardType, setCardType] = useState<'duck' | 'goose'>('duck');

  // 选中的卡片（用于联动趋势图）
  const [selectedCard, setSelectedCard] = useState<{featherType: 'WD' | 'WG' | 'GD' | 'GG', spec: number} | null>(null);

  // 趋势图状态
  const [trendDays, setTrendDays] = useState<30 | 90>(30);
  const [trendFeatherType, setTrendFeatherType] = useState<'WG' | 'WD' | 'GG' | 'GD'>('WD');
  const [trendSpec, setTrendSpec] = useState<95 | 90 | 80 | 70>(90);

  // 数据源时效信息
  const [sourceDates, setSourceDates] = useState<{ key: string; label: string; latest_date: string }[]>([]);
  const [fetchTime, setFetchTime] = useState<string>('');

  // 加载价格数据
  useEffect(() => {
    async function loadPriceData() {
      setLoading(true);
      setFetchTime(new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }));
      try {
        // 从后端 API 加载数据
        const result = await priceApi.getLatest();
        if (result) {
          setPriceDate(result.date);
          setDataSources(result.sources || []);
          setQualityScore(result.quality?.overall_score || 0);

          // 加载各数据源时效
          try {
            const freshness = await priceApi.getFreshness();
            if (freshness.sources.length) {
              setSourceDates(freshness.sources);
            }
          } catch { /* freshness 非关键 */ }
          processUnifiedData(result.entries, result.date);
        }
      } catch (error) {
        console.error('加载价格数据失败:', error);
      } finally {
        setLoading(false);
      }
    }

    loadPriceData();
  }, []);

  useEffect(() => {
    async function loadOverview() {
      setOverviewLoading(true);
      try {
        const overview = await marketApi.getOverview();
        if (overview) {
          setMarketJudgement(overview.judgement);
          setMarketEvents(overview.events || []);
        }
      } catch (error) {
        console.error('加载行情判断失败:', error);
      } finally {
        setOverviewLoading(false);
      }
    }

    loadOverview();
  }, []);

  // 当 cardType 变化时更新展示的卡片，并自动选择第一个卡片联动趋势图
  useEffect(() => {
    const cards = cardType === 'duck' ? allDuckCards : allGooseCards;
    setPriceCards(cards.slice(0, 6));

    // 自动选择第一个卡片并更新趋势图
    if (cards.length > 0) {
      const firstCard = cards[0];
      const labelParts = firstCard.label.split(' ');
      if (labelParts.length >= 2) {
        const featherName = labelParts[0];
        const specStr = labelParts[1].replace('%', '');
        const spec = parseInt(specStr) as 90 | 80 | 70;

        const featherTypeMap: Record<string, 'WD' | 'WG' | 'GD' | 'GG'> = {
          '白鸭绒': 'WD',
          '白鹅绒': 'WG',
          '灰鸭绒': 'GD',
          '灰鹅绒': 'GG',
        };

        const featherType = featherTypeMap[featherName];
        if (featherType) {
          setSelectedCard({ featherType, spec });
          setTrendFeatherType(featherType);
          setTrendSpec(spec);
          loadTrendData(featherType, spec, trendDays);
        }
      }
    }
  }, [cardType, allDuckCards, allGooseCards]);

  // 处理统一格式数据
  function processUnifiedData(entries: Record<string, UnifiedPriceEntry>, date: string) {
    // 首页卡片 SKU（只展示 70%/80%/90% 三个规格）
    // 服装标 FB 是三网站都有的标准，数据最全
    const allFBSkus = [
      // 白鸭绒 (WD) - 三源数据最全
      'FB-WD-90', 'FB-WD-80', 'FB-WD-70',
      // 灰鸭绒 (GD)
      'FB-GD-90', 'FB-GD-80', 'FB-GD-70',
      // 白鹅绒 (WG)
      'FB-WG-90', 'FB-WG-80', 'FB-WG-70',
      // 灰鹅绒 (GG)
      'FB-GG-90', 'FB-GG-80', 'FB-GG-70',
    ];

    // 构建卡片数据
    const cards: PriceSnapshot[] = [];
    const tableData: PriceEntry[] = [];
    const rawDownData: PriceEntry[] = [];
    const rawFeatherData: PriceEntry[] = [];

    // 遍历所有条目
    Object.entries(entries).forEach(([sku, entry]) => {
      const change = entry.sevenDayFluctuation || 0;
      const displayPrice = entry.ourPrice || entry.unitPrice;

      // 处理原料绒/原料毛数据
      if (sku.startsWith('RD-') || sku.startsWith('RF-')) {
        const isRawDown = sku.startsWith('RD-');
        const region = entry.featherType;
        const rawEntry: PriceEntry = {
          id: sku,
          category: isRawDown ? '原料绒' : '原料毛',
          spec: region,
          standard: isRawDown ? '原料绒' : '原料毛',
          price: displayPrice,
          change: change,
          changePercent: change,
          source: '唐贸',
          date: date,
          updatedAt: date,
          ourPrice: entry.ourPrice,
          algorithm: entry.algorithm,
          sourceCount: entry.sourceCount,
          sourcePrices: entry.sourcePrices,
        };
        if (isRawDown) {
          rawDownData.push(rawEntry);
        } else {
          rawFeatherData.push(rawEntry);
        }
        tableData.push(rawEntry);
        return;
      }

      // 表格数据（全标准）
      tableData.push({
        id: sku,
        category: (FEATHER_TYPE_NAMES[entry.featherType] || entry.featherType) as PriceEntry['category'],
        spec: `${entry.specification}%`,
        standard: (STANDARD_NAMES[entry.standard] || entry.standard) as PriceEntry['standard'],
        price: displayPrice,
        change: change,
        changePercent: change,
        source: (entry.source === 'cn_down' ? '羽金' : entry.source === 'cfd' ? '中羽' : '唐贸') as PriceEntry['source'],
        date: date,
        updatedAt: date,
        ourPrice: entry.ourPrice,
        algorithm: entry.algorithm,
        sourceCount: entry.sourceCount,
        sourcePrices: entry.sourcePrices,
      });

      // 服装标 FB 卡片
      if (allFBSkus.includes(sku)) {
        cards.push({
          label: `${FEATHER_TYPE_NAMES[entry.featherType] || ''} ${entry.specification}%`,
          price: entry.unitPrice,
          change: change,
          changePercent: change,
          ourPrice: entry.ourPrice,
          algorithm: entry.algorithm,
          sourceCount: entry.sourceCount,
          sourcePrices: entry.sourcePrices,
        });
      }
    });

    // 存储所有卡片数据，按类型分组
    const duckCards = cards.filter(c => c.label.includes('鸭绒'));
    const gooseCards = cards.filter(c => c.label.includes('鹅绒'));

    // 按规格排序（90% > 80% > 70%）
    const specOrder = (label: string) => {
      if (label.includes('90%')) return 0;
      if (label.includes('80%')) return 1;
      if (label.includes('70%')) return 2;
      return 3;
    };

    // 按颜色排序（白 > 灰）
    const colorOrder = (label: string) => {
      if (label.includes('白')) return 0;
      if (label.includes('灰')) return 1;
      return 2;
    };

    // 鸭绒：白鸭绒在前，灰鸭绒在后；同颜色按规格排序
    duckCards.sort((a, b) => {
      const specDiff = specOrder(a.label) - specOrder(b.label);
      if (specDiff !== 0) return specDiff;
      return colorOrder(a.label) - colorOrder(b.label);
    });

    // 鹅绒：白鹅绒在前，灰鹅绒在后；同颜色按规格排序
    gooseCards.sort((a, b) => {
      const specDiff = specOrder(a.label) - specOrder(b.label);
      if (specDiff !== 0) return specDiff;
      return colorOrder(a.label) - colorOrder(b.label);
    });

    // 存储分类后的卡片数据
    setAllDuckCards(duckCards);
    setAllGooseCards(gooseCards);
    setTableEntries(tableData);
    setRawDownEntries(rawDownData);
    setRawFeatherEntries(rawFeatherData);
    // 趋势图数据由 cardType useEffect 在 allDuckCards/allGooseCards 更新后自动加载
  }

  // 加载趋势数据
  async function loadTrendData(featherType: string, spec: number, days: number) {
    try {
      const trend = await priceApi.getTrend('FB', featherType, spec, days);
      if (trend.length > 0) {
        setTrendData(trend.map(t => ({ date: t.date, price: t.unitPrice })));
      } else {
        setTrendData([]);
      }
    } catch {
      setTrendData([]);
    }
  }

  // 首页趋势图规格选项（只展示 70%/80%/90%）
  const specOptions = [90, 80, 70] as const;

  // 处理卡片点击（联动趋势图）
  const handleCardClick = (card: PriceSnapshot) => {
    // 解析 label: "白鸭绒 90%" -> featherType: "WD", spec: 90
    const labelParts = card.label.split(' ');
    if (labelParts.length < 2) return;

    const featherName = labelParts[0]; // 白鸭绒, 白鹅绒, 灰鸭绒, 灰鹅绒
    const specStr = labelParts[1].replace('%', '');
    const spec = parseInt(specStr) as 90 | 80 | 70;

    // 映射品类名称到代码
    const featherTypeMap: Record<string, 'WD' | 'WG' | 'GD' | 'GG'> = {
      '白鸭绒': 'WD',
      '白鹅绒': 'WG',
      '灰鸭绒': 'GD',
      '灰鹅绒': 'GG',
    };

    const featherType = featherTypeMap[featherName];
    if (!featherType) return;

    // 更新状态并加载趋势数据
    setSelectedCard({ featherType, spec });
    setTrendFeatherType(featherType);
    setTrendSpec(spec);
    loadTrendData(featherType, spec, trendDays);
  };

  // 判断卡片是否选中
  const isCardSelected = (card: PriceSnapshot): boolean => {
    if (!selectedCard) return false;
    const labelParts = card.label.split(' ');
    if (labelParts.length < 2) return false;

    const featherName = labelParts[0];
    const specStr = labelParts[1].replace('%', '');
    const spec = parseInt(specStr);

    const featherTypeMap: Record<string, 'WD' | 'WG' | 'GD' | 'GG'> = {
      '白鸭绒': 'WD',
      '白鹅绒': 'WG',
      '灰鸭绒': 'GD',
      '灰鹅绒': 'GG',
    };

    return featherTypeMap[featherName] === selectedCard.featherType && spec === selectedCard.spec;
  };

  // 新闻数据
  const [newsItems, setNewsItems] = useState<Array<{
    id: string;
    category: string;
    title: string;
    excerpt: string;
    source: string;
    date: string;
  }>>([]);
  const [newsLoading, setNewsLoading] = useState(true);

  // 加载新闻数据
  useEffect(() => {
    async function loadNews() {
      setNewsLoading(true);
      try {
        const res = await fetch('/api/news?limit=6');
        if (res.ok) {
          const data = await res.json();
          const items = (data.items || []).map((item: any) => ({
            id: item.id,
            category: item.category || '行业动态',
            title: item.title,
            excerpt: item.summary || '',
            source: item.source,
            date: item.publishedAt,
          }));
          setNewsItems(items);
        }
      } catch (error) {
        console.error('加载新闻失败:', error);
      } finally {
        setNewsLoading(false);
      }
    }
    loadNews();
  }, []);

  return (
    <div className="space-y-6">
      {/* 今日判断 */}
      <section className="bg-surface border border-border rounded-lg overflow-hidden shadow-sm">
        <div className="grid lg:grid-cols-[1.1fr_0.9fr]">
          <div className="p-5 md:p-7">
            <div className="flex items-center gap-2 mb-3">
              <span className="text-xs font-semibold text-primary bg-primary/10 px-2 py-1 rounded">今日判断</span>
              <span className="text-xs text-text-muted">{priceDate || '等待行情数据'}</span>
            </div>
            {overviewLoading ? (
              <div className="space-y-3">
                <div className="skeleton h-7 w-64 rounded"></div>
                <div className="skeleton h-4 w-full rounded"></div>
                <div className="skeleton h-4 w-4/5 rounded"></div>
              </div>
            ) : marketJudgement ? (
              <>
                <h1 className="font-display text-2xl md:text-3xl text-text tracking-tight leading-tight">
                  {marketJudgement.title}
                </h1>
                <p className="text-sm md:text-base text-text-secondary mt-3 leading-relaxed max-w-2xl">
                  {marketJudgement.summary}
                </p>
                <div className="grid sm:grid-cols-3 gap-2 mt-5">
                  {marketJudgement.reasons.slice(0, 3).map((reason) => (
                    <div key={reason} className="rounded-md bg-bg border border-border px-3 py-2 text-xs text-text-secondary">
                      {reason}
                    </div>
                  ))}
                </div>
                {marketJudgement.riskFlags.length > 0 && (
                  <div className="mt-4 flex flex-wrap gap-2">
                    {marketJudgement.riskFlags.map((flag) => (
                      <span key={flag} className="text-xs text-accent bg-accent/10 px-2 py-1 rounded">
                        {flag}
                      </span>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <p className="text-text-muted">今日行情判断暂不可用。</p>
            )}
          </div>
          <div className="p-5 md:p-7 bg-bg/70 border-t lg:border-t-0 lg:border-l border-border">
            <div className="text-xs font-semibold text-text-muted mb-3">行情事件流</div>
            <div className="space-y-3">
              {marketEvents.slice(0, 3).map((event) => (
                <a key={event.id} href={`/news/${event.id}`} className="block rounded-md bg-surface border border-border px-3 py-3 hover:border-primary/40 transition-fast">
                  <div className="flex items-center gap-2 mb-1">
                    <span className={cn(
                      "text-[10px] font-semibold px-1.5 py-0.5 rounded",
                      event.impactDirection === '利多' ? 'bg-up/10 text-up' :
                        event.impactDirection === '利空' ? 'bg-down/10 text-down' :
                          'bg-border text-text-secondary'
                    )}>
                      {event.impactDirection || '中性'}
                    </span>
                    <span className="text-[10px] text-text-muted">{event.eventType || event.category}</span>
                    <span className="text-[10px] text-text-muted ml-auto">{event.impactIntensity || '弱'}</span>
                  </div>
                  <div className="text-sm font-semibold text-text line-clamp-2">{event.title}</div>
                </a>
              ))}
              {marketEvents.length === 0 && (
                <div className="text-sm text-text-muted">暂无高相关事件，等待下一轮采集。</div>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* Hero: 价格快照 */}
      <section className="bg-surface rounded-lg border border-border p-6 md:p-8 shadow-sm">
        <div className="flex flex-col gap-1 mb-2">
          <h1 className="font-display text-2xl md:text-3xl text-text tracking-tight">今日行情快照</h1>
          <p className="text-sm text-text-muted">
            {priceDate || '加载中...'} · 数据来源: {dataSources.map(s => SOURCE_SHORT[s] || s).join(' + ') || '羽金'}
            {qualityScore > 0 && <span className="ml-2 text-primary">质量评分 {qualityScore}%</span>}
          </p>
          {sourceDates.length > 0 && (
            <p className="text-xs text-text-muted">
              数据更新: {sourceDates.map(s => `${s.label} ${s.latest_date}`).join(' | ')}
              {fetchTime && <span className="ml-2 opacity-60">页面加载于 {fetchTime}</span>}
            </p>
          )}
        </div>
        <div className="mb-4 p-3 rounded-lg bg-primary/5 border border-primary/10">
          <p className="text-sm text-text-secondary">
            <span className="font-semibold text-primary">综合报价</span> = 多数据源统一校准后的报价，点击卡片查看各来源详情
          </p>
        </div>
        {/* 鸭绒/鹅绒切换 */}
        <div className="flex items-center gap-2 mb-4">
          <button
            onClick={() => setCardType('duck')}
            className={cn(
              'px-4 py-2 rounded-md text-sm transition-fast btn-press',
              cardType === 'duck'
                ? 'bg-primary text-white font-bold shadow-sm ring-1 ring-primary'
                : 'bg-bg border border-border text-text-secondary font-medium hover:border-primary hover:text-primary'
            )}
          >
            鸭绒
          </button>
          <button
            onClick={() => setCardType('goose')}
            className={cn(
              'px-4 py-2 rounded-md text-sm transition-fast btn-press',
              cardType === 'goose'
                ? 'bg-primary text-white font-bold shadow-sm ring-1 ring-primary'
                : 'bg-bg border border-border text-text-secondary font-medium hover:border-primary hover:text-primary'
            )}
          >
            鹅绒
          </button>
          <span className="text-xs text-text-muted ml-2">
            服装标 · 共 {priceCards.length} 个规格
          </span>
        </div>
        {loading ? (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <div key={i} className="p-4 rounded-lg bg-bg border border-border overflow-hidden">
                <div className="skeleton h-3 w-16 mb-2 rounded"></div>
                <div className="skeleton h-8 w-20 mb-2 rounded"></div>
                <div className="skeleton h-3 w-12 rounded"></div>
              </div>
            ))}
          </div>
        ) : priceCards.length > 0 ? (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
            {priceCards.map((card) => {
              const isSelected = isCardSelected(card);
              return (
                <div
                  key={card.label}
                  onClick={() => handleCardClick(card)}
                  className={cn(
                    "cursor-pointer transition-normal",
                    isSelected && "ring-2 ring-primary ring-offset-2 ring-offset-bg rounded-lg"
                  )}
                >
                  {card.ourPrice && card.algorithm ? (
                    <OurPriceCard
                      label={card.label}
                      ourPrice={card.ourPrice}
                      algorithm={card.algorithm}
                      sourceCount={card.sourceCount || 1}
                      change={card.change}
                      sourcePrices={card.sourcePrices}
                    />
                  ) : (
                    <PriceCard {...card} />
                  )}
                </div>
              );
            })}
          </div>
        ) : (
          <div className="p-8 text-center text-text-muted">
            暂无价格数据，请检查数据文件
          </div>
        )}
      </section>

      {/* 价格趋势图 */}
      <section className="bg-surface rounded-lg border border-border p-6 shadow-sm">
        <div className="flex flex-col gap-4 mb-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-heading text-lg font-bold text-text">
                {FEATHER_TYPE_NAMES[trendFeatherType]} {trendSpec}% 价格趋势
              </h2>
              <p className="text-xs text-text-muted mt-1">点击上方卡片切换品类</p>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => { setTrendDays(30); loadTrendData(trendFeatherType, trendSpec, 30); }}
                className={cn(
                  'px-3 py-1.5 text-xs rounded-md transition-fast btn-press',
                  trendDays === 30
                    ? 'bg-primary text-white font-bold shadow-sm'
                    : 'bg-bg border border-border text-text-secondary font-medium hover:border-primary hover:text-primary'
                )}
              >
                30日
              </button>
              <button
                onClick={() => { setTrendDays(90); loadTrendData(trendFeatherType, trendSpec, 90); }}
                className={cn(
                  'px-3 py-1.5 text-xs rounded-md transition-fast btn-press',
                  trendDays === 90
                    ? 'bg-primary text-white font-bold shadow-sm'
                    : 'bg-bg border border-border text-text-secondary font-medium hover:border-primary hover:text-primary'
                )}
              >
                90日
              </button>
            </div>
          </div>
          {/* 规格选择器 */}
          <div className="flex flex-wrap gap-2 items-center">
            <span className="text-xs text-text-muted mr-2">规格:</span>
            {specOptions.map((spec) => (
              <button
                key={spec}
                onClick={() => { setTrendSpec(spec); loadTrendData(trendFeatherType, spec, trendDays); }}
                className={cn(
                  'px-3 py-1.5 text-xs rounded-md transition-fast btn-press',
                  trendSpec === spec
                    ? 'bg-primary text-white font-bold shadow-sm'
                    : 'bg-bg border border-border text-text-secondary font-medium hover:border-primary hover:text-primary'
                )}
              >
                {spec}%
              </button>
            ))}
          </div>
        </div>
        <div className="h-64">
          <TrendChart data={trendData} />
        </div>
        {/* 查看更多价格走势 — 与图表保留间距，避免视觉交叉 */}
        <div className="flex justify-end pt-6 mt-2 border-t border-border/60">
          <a
            href="/trend"
            className="inline-flex items-center gap-1 text-sm text-primary hover:text-primary-dark font-medium transition-fast"
          >
            查看更多价格走势
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
            </svg>
          </a>
        </div>
      </section>

      {/* 采购建议卡片 */}
      <section className="bg-gradient-to-br from-primary to-primary-dark rounded-lg p-6 text-white">
        <div className="text-xs font-semibold uppercase tracking-wider opacity-70 mb-2">采购建议</div>
        <h2 className="font-display text-xl md:text-2xl mb-3">
          {selectedCard
            ? `${FEATHER_TYPE_NAMES[selectedCard.featherType]} ${selectedCard.spec}% 价格分析`
            : '请点击上方卡片查看采购建议'}
        </h2>
        <p className="text-sm opacity-85 leading-relaxed max-w-xl">
          {selectedCard ? (
            <>
              {(() => {
                const card = priceCards.find(c => {
                  const labelParts = c.label.split(' ');
                  const spec = parseInt(labelParts[1]?.replace('%', '') || '0');
                  const featherName = labelParts[0];
                  const featherTypeMap: Record<string, string> = {
                    '白鸭绒': 'WD', '白鹅绒': 'WG', '灰鸭绒': 'GD', '灰鹅绒': 'GG',
                  };
                  return featherTypeMap[featherName] === selectedCard.featherType && spec === selectedCard.spec;
                });
                if (!card) return '暂无该品类的详细数据。';

                const change = card.change || 0;
                const trend = change > 2 ? '明显上涨' : change > 0 ? '小幅上行' : change < -2 ? '明显下跌' : change < 0 ? '小幅回落' : '保持稳定';
                const advice = change > 2
                  ? '建议观望，等待回调机会'
                  : change > 0
                    ? '若需求稳定可考虑分批采购'
                    : change < -2
                      ? '可考虑逢低适量采购'
                      : change < 0
                        ? '可关注后续走势，适时采购'
                        : '市场观望情绪浓厚，可按需采购';

                return `近7日价格${trend}，涨跌幅 ${change > 0 ? '+' : ''}${change.toFixed(1)}%。${advice}。`;
              })()}
            </>
          ) : (
            '点击上方任意价格卡片，可查看该品类的详细采购建议和市场分析。'
          )}
        </p>
        <a
          href="/advice"
          className="mt-4 inline-flex items-center gap-2 px-4 py-2 rounded-md bg-white/15 text-white text-sm font-semibold hover:bg-white/25 transition-fast"
        >
          更多采购建议分析
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
          </svg>
        </a>
      </section>

      {/* 价格明细表 — 展示全量数据 */}
      {(() => {
        // 排序：有涨跌幅的数据优先，然后按涨跌幅绝对值降序
        const sortedEntries = [...tableEntries].sort((a, b) => {
          const aChange = Math.abs(a.change || 0);
          const bChange = Math.abs(b.change || 0);
          // 有涨跌幅的排前面
          if (aChange > 0 && bChange === 0) return -1;
          if (aChange === 0 && bChange > 0) return 1;
          // 都有涨跌幅，按绝对值降序
          return bChange - aChange;
        });

        // 限制展示 15 行
        const displayEntries = sortedEntries.slice(0, 15);
        const hasMore = sortedEntries.length > 15;

        return displayEntries.length > 0 ? (
          <div className="space-y-3">
            <DataTable entries={displayEntries} allEntries={tableEntries} />
            {hasMore && (
              <div className="flex justify-end">
                <a
                  href="/compare"
                  className="inline-flex items-center gap-1 text-sm text-primary hover:text-primary-dark font-medium transition-fast"
                >
                  查看更多数据与对比
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                  </svg>
                </a>
              </div>
            )}
          </div>
        ) : (
          <div className="p-8 text-center text-text-muted bg-surface rounded-lg border border-border">
            暂无数据
</div>
        );
      })()}

      {/* 原料绒 / 原料毛 专属展示区 */}
      {(rawDownEntries.length > 0 || rawFeatherEntries.length > 0) && (
        <section className="bg-surface rounded-lg border border-border overflow-hidden shadow-sm">
          <div className="p-5 border-b border-border">
            <h2 className="font-heading text-lg font-bold text-text">原料行情</h2>
            <p className="text-xs text-text-muted mt-1">数据来源：唐贸羽绒城</p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="bg-primary/4">
                  <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">品种</th>
                  <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">产区</th>
                  <th className="px-4 py-3 text-left font-heading font-semibold text-primary text-xs uppercase tracking-wider">综合报价</th>
                  <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">来源对比</th>
                  <th className="px-4 py-3 text-left font-heading font-semibold text-neutral text-xs uppercase tracking-wider">涨跌</th>
                </tr>
              </thead>
              <tbody>
                {rawDownEntries.length > 0 && (
                  <>
                    <tr className="bg-bg">
                      <td colSpan={5} className="px-4 py-2 font-heading font-semibold text-text-muted text-xs uppercase tracking-wider">
                        原料绒
                      </td>
                    </tr>
                    {rawDownEntries.map((entry) => (
                      <tr key={entry.id} className="border-b border-border last:border-0 hover:bg-primary/4 transition-fast">
                        <td className="px-4 py-3 font-semibold text-text">白鸭绒</td>
                        <td className="px-4 py-3">{entry.spec}</td>
                        <td className="px-4 py-3">
                          <span className="font-bold text-primary text-base">
                            ¥{formatPrice(entry.ourPrice || entry.price)}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          {entry.sourcePrices && Object.keys(entry.sourcePrices).length > 0 ? (
                            <div className="flex flex-wrap gap-1">
                              {Object.entries(entry.sourcePrices).map(([src, data]) => (
                                <span key={src} className={cn(
                                  'text-[10px] px-1.5 py-0.5 rounded font-medium',
                                  src === 'downmall' ? 'bg-border text-text-secondary' : 'bg-primary/6 text-primary'
                                )}>
                                  {SOURCE_SHORT[src] || src}: ¥{formatPrice(data.unitPrice)}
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
                  </>
                )}
                {rawFeatherEntries.length > 0 && (
                  <>
                    <tr className="bg-bg">
                      <td colSpan={5} className="px-4 py-2 font-heading font-semibold text-text-muted text-xs uppercase tracking-wider">
                        原料毛
                      </td>
                    </tr>
                    {rawFeatherEntries.map((entry) => (
                      <tr key={entry.id} className="border-b border-border last:border-0 hover:bg-primary/4 transition-fast">
                        <td className="px-4 py-3 font-semibold text-text">白鸭毛</td>
                        <td className="px-4 py-3">{entry.spec}</td>
                        <td className="px-4 py-3">
                          <span className="font-bold text-primary text-base">
                            ¥{formatPrice(entry.ourPrice || entry.price)}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          {entry.sourcePrices && Object.keys(entry.sourcePrices).length > 0 ? (
                            <div className="flex flex-wrap gap-1">
                              {Object.entries(entry.sourcePrices).map(([src, data]) => (
                                <span key={src} className={cn(
                                  'text-[10px] px-1.5 py-0.5 rounded font-medium',
                                  src === 'downmall' ? 'bg-border text-text-secondary' : 'bg-primary/6 text-primary'
                                )}>
                                  {SOURCE_SHORT[src] || src}: ¥{formatPrice(data.unitPrice)}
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
                  </>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* 行情事件流 */}
      <section>
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-heading text-xl font-bold text-text flex items-center gap-2">
            <svg className="w-5 h-5 text-primary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
              <polyline points="14 2 14 8 20 8" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            行情事件流
          </h2>
          <a
            href="/news"
            className="inline-flex items-center gap-1 text-sm text-primary hover:text-primary-dark font-medium transition-fast"
          >
            查看全部事件
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
            </svg>
          </a>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {newsLoading ? (
            // 加载骨架屏
            [1, 2, 3, 4, 5, 6].map((i) => (
              <div key={i} className="bg-surface rounded-lg border border-border p-5">
                <div className="skeleton h-3 w-20 mb-2 rounded"></div>
                <div className="skeleton h-5 w-full mb-2 rounded"></div>
                <div className="skeleton h-4 w-full mb-1 rounded"></div>
                <div className="skeleton h-4 w-3/4 mb-3 rounded"></div>
                <div className="skeleton h-3 w-24 rounded"></div>
              </div>
            ))
          ) : marketEvents.length > 0 ? (
            marketEvents.map((event) => (
              <NewsCard
                key={event.id}
                id={event.id}
                category={`${event.impactDirection || '中性'} · ${event.eventType || event.category}`}
                title={event.title}
                excerpt={event.excerpt}
                source={event.source}
                date={event.publishedAt}
              />
            ))
          ) : newsItems.length > 0 ? (
            newsItems.map((news) => (
              <NewsCard key={news.id} {...news} />
            ))
          ) : (
            <div className="col-span-3 p-8 text-center text-text-muted">
              暂无新闻数据
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
