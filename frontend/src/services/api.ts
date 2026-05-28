// API 服务层 — 对接后端统一价格数据和 TrendRadar 新闻
import type { NewsItem } from '../types';

// 开发环境：空字符串 + vite 代理 → localhost:5182
// 生产环境：构建时注入 VITE_API_BASE，或默认使用相对路径（前后端同域部署）
const API_BASE = import.meta.env.VITE_API_BASE ?? '';

// ═══════════════════════════════════════════════════
// 常量映射
// ═══════════════════════════════════════════════════

export const FEATHER_TYPE_NAMES: Record<string, string> = {
  WD: '白鸭绒',
  GD: '灰鸭绒',
  WG: '白鹅绒',
  GG: '灰鹅绒',
};

export const STANDARD_NAMES: Record<string, string> = {
  GB: '国标',
  FB: '服装标',
  QB: '寝具标',
  EN: '欧标',
  US: '美标',
  JP: '日标',
  RD: '原料绒',
  RF: '原料毛',
};

export const SPECIFICATIONS = [95, 90, 85, 80, 70, 60, 50] as const;

// ═══════════════════════════════════════════════════
// 类型定义
// ═══════════════════════════════════════════════════

/** 单个数据源的价格信息 */
export interface SourcePrice {
  unitPrice: number;
  date: string;
  sevenDayFluctuation: number;
  isFallback?: boolean;
  fallbackReason?: string;
  previousUnitPrice?: number | null;
  dayChangePct?: number | null;
  isOutlier?: boolean;
}

/** 统一价格条目 */
export interface UnifiedPriceEntry {
  sku: string;
  standard: string;
  featherType: string;
  specification: number;
  price: number;          // 万元/吨
  unitPrice: number;      // 元/公斤
  // 我们的报价（核心价值）
  ourPrice: number;       // 我们的报价 (元/公斤)
  algorithm: string;      // 算法: "three_source_avg" | "two_source_avg" | "single_source" | "no_data"
  sourceCount: number;    // 数据源数量
  sourcePrices: Record<string, SourcePrice>;  // 各数据源价格
  sevenDayFluctuation: number;
  comparedLastYear: number;
  date: string;
  source: string;
}

export interface PriceSnapshotEntry {
  sku: string;
  standard: string;
  standardName: string;
  featherType: string;
  featherTypeName: string;
  specification: number;
  price: number;
  unitPrice: number;
  change: number;
  trend: 'up' | 'down' | 'stable';
  source: string;
  date: string;
}

export interface PriceTrendPoint {
  date: string;
  price: number;
  unitPrice: number;
  change: number;
}

export interface PurchaseAdvice {
  id: string;
  title: string;
  content: string;
  category: string;
  priority: 'high' | 'medium' | 'low';
  createdAt: string;
}

export interface KnowledgeItem {
  id: string;
  title: string;
  content: string;
  category: string;
  tags: string[];
}

export interface QualityMetrics {
  completeness: number;
  consistency: number;
  timeliness: number;
  accuracy: number;
  overall_score: number;
}

export interface MarketJudgement {
  stance: 'strong' | 'steady' | 'weak' | 'neutral' | string;
  title: string;
  summary: string;
  reasons: string[];
  riskFlags: string[];
  updatedAt: string;
}

export interface MarketEvent {
  id: string;
  title: string;
  excerpt: string;
  source: string;
  publishedAt: string;
  category: string;
  tags: string[];
  relevanceScore?: number;
  qualityScore?: number;
  impactDirection?: string;
  impactIntensity?: string;
  impactTargets?: string[];
  eventType?: string;
}

export interface InformationStatus {
  newsTotal: number;
  fresh48hTotal?: number;
  knowledgeTotal: number;
  sourceCount: number;
  latestCollectedAt: string | null;
  avgQuality: number;
  avgRelevance: number;
  categories: Array<{ category: string; count: number }>;
  sources: Array<{ source: string; count: number; avgQuality: number }>;
  freshSources?: Array<{ source: string; count: number; avgQuality: number }>;
}

// ═══════════════════════════════════════════════════
// 工具函数
// ═══════════════════════════════════════════════════

export function generateSku(standard: string, featherType: string, spec: number): string {
  return `${standard}-${featherType}-${spec}`;
}

export function parseSku(sku: string): { standard: string; featherType: string; spec: number } | null {
  const parts = sku.split('-');
  if (parts.length !== 3) return null;
  return { standard: parts[0], featherType: parts[1], spec: parseInt(parts[2]) };
}

export function getSkuDisplayName(sku: string): string {
  const parsed = parseSku(sku);
  if (!parsed) return sku;
  return `${STANDARD_NAMES[parsed.standard] || parsed.standard}-${FEATHER_TYPE_NAMES[parsed.featherType] || parsed.featherType}-${parsed.spec}%`;
}

export function formatPrice(price: number, unit: '万元/吨' | '元/公斤' = '万元/吨'): string {
  if (unit === '万元/吨') {
    return price.toFixed(2);
  }
  return price.toFixed(0);
}

// ═══════════════════════════════════════════════════
// 价格 API
// ═══════════════════════════════════════════════════

export const priceApi = {
  /** 获取最新价格数据（统一格式） */
  async getLatest(): Promise<{
    date: string;
    sources: string[];
    quality: QualityMetrics;
    entries: Record<string, UnifiedPriceEntry>;
  }> {
    const res = await fetch(`${API_BASE}/api/prices/latest`);
    if (!res.ok) throw new Error('获取价格数据失败');
    return await res.json();
  },

  /** 获取指定日期价格数据 */
  async getByDate(date: string): Promise<{
    date: string;
    sources: string[];
    quality: QualityMetrics;
    entries: Record<string, UnifiedPriceEntry>;
  }> {
    const res = await fetch(`${API_BASE}/api/prices/${date}`);
    if (!res.ok) throw new Error(`获取 ${date} 价格数据失败`);
    return await res.json();
  },

  /** 获取价格快照（首页卡片） */
  async getSnapshot(): Promise<PriceSnapshotEntry[]> {
    const res = await fetch(`${API_BASE}/api/prices/snapshot`);
    if (!res.ok) return [];
    return await res.json();
  },

  /** 获取价格趋势 */
  async getTrend(
    standard: string = 'FB',
    featherType: string = 'WD',
    specification: number = 90,
    days: number = 30
  ): Promise<PriceTrendPoint[]> {
    const params = new URLSearchParams({
      standard,
      feather_type: featherType,
      specification: String(specification),
      days: String(days),
    });
    const res = await fetch(`${API_BASE}/api/prices/trend?${params}`);
    if (!res.ok) return [];
    return await res.json();
  },

  /** 获取价格对比数据 */
  async getCompare(
    skus: string[],
    days: number = 30
  ): Promise<Record<string, PriceTrendPoint[]>> {
    const params = new URLSearchParams({
      skus: skus.join(','),
      days: String(days),
    });
    const res = await fetch(`${API_BASE}/api/prices/compare?${params}`);
    if (!res.ok) return {};
    return await res.json();
  },

  /** 获取可用日期列表 */
  async getDates(): Promise<{ dates: string[]; latest: string | null }> {
    const res = await fetch(`${API_BASE}/api/prices/dates`);
    if (!res.ok) return { dates: [], latest: null };
    return await res.json();
  },
};

// ═══════════════════════════════════════════════════
// 行情总览 API
// ═══════════════════════════════════════════════════

export const marketApi = {
  async getOverview(): Promise<{
    date: string | null;
    judgement: MarketJudgement;
    events: MarketEvent[];
  } | null> {
    const res = await fetch(`${API_BASE}/api/market/overview`);
    if (!res.ok) return null;
    return await res.json();
  },
};

// ═══════════════════════════════════════════════════
// 新闻 API
// ═══════════════════════════════════════════════════

export const newsApi = {
  /** 获取新闻列表 */
  async getList(params?: {
    category?: string;
    source?: string;
    limit?: number;
    offset?: number;
    maxAgeHours?: number;
    minQuality?: number;
    minRelevance?: number;
  }): Promise<{ total: number; items: NewsItem[] }> {
    const searchParams = new URLSearchParams();
    if (params?.category) searchParams.set('category', params.category);
    if (params?.source) searchParams.set('source', params.source);
    if (params?.limit) searchParams.set('limit', String(params.limit));
    if (params?.offset) searchParams.set('offset', String(params.offset));
    if (params?.maxAgeHours) searchParams.set('maxAgeHours', String(params.maxAgeHours));
    if (params?.minQuality !== undefined) searchParams.set('minQuality', String(params.minQuality));
    if (params?.minRelevance !== undefined) searchParams.set('minRelevance', String(params.minRelevance));

    const res = await fetch(`${API_BASE}/api/news?${searchParams}`);
    if (!res.ok) return { total: 0, items: [] };
    return await res.json();
  },
};

export const informationApi = {
  async getStatus(): Promise<InformationStatus | null> {
    const res = await fetch(`${API_BASE}/api/information/status`);
    if (!res.ok) return null;
    return await res.json();
  },
};

// ═══════════════════════════════════════════════════
// 采购建议 API
// ═══════════════════════════════════════════════════

export const adviceApi = {
  /** 获取采购建议 */
  async getList(): Promise<PurchaseAdvice[]> {
    const res = await fetch(`${API_BASE}/api/advice`);
    if (!res.ok) return [];
    return await res.json();
  },
};

// ═══════════════════════════════════════════════════
// 知识库 API
// ═══════════════════════════════════════════════════

export const knowledgeApi = {
  /** 获取知识列表 */
  async getList(params?: {
    category?: string;
    limit?: number;
  }): Promise<KnowledgeItem[]> {
    const searchParams = new URLSearchParams();
    if (params?.category) searchParams.set('category', params.category);
    if (params?.limit) searchParams.set('limit', String(params.limit));

    const res = await fetch(`${API_BASE}/api/knowledge?${searchParams}`);
    if (!res.ok) return [];
    return await res.json();
  },
};

// ═══════════════════════════════════════════════════
// 健康检查
// ═══════════════════════════════════════════════════

export const healthApi = {
  async check(): Promise<{ status: string; timestamp: string; latest_price_date: string }> {
    const res = await fetch(`${API_BASE}/api/health`);
    if (!res.ok) throw new Error('API 健康检查失败');
    return await res.json();
  },
};

// ═══════════════════════════════════════════════════
// 本地数据加载 (开发模式，无后端时使用)
// ═══════════════════════════════════════════════════

/** 直接从统一格式 JSON 文件加载数据 (开发用) */
export const localDataApi = {
  async loadPriceData(date: string): Promise<{
    date: string;
    sources: string[];
    quality: QualityMetrics;
    entries: Record<string, UnifiedPriceEntry>;
  } | null> {
    try {
      // 优先加载 simple 格式
      const res = await fetch(`/data/${date}_simple.json`);
      if (res.ok) {
        const raw = await res.json();
        return {
          date: raw.date,
          sources: raw.sources || [],
          quality: raw.quality || {},
          entries: raw.entries || {},
        };
      }
      // 回退到完整格式
      const res2 = await fetch(`/data/${date}.json`);
      if (res2.ok) {
        const raw = await res2.json();
        return {
          date: raw.date,
          sources: raw.sources || [],
          quality: raw.quality || {},
          entries: raw.entries || {},
        };
      }
      return null;
    } catch {
      return null;
    }
  },

  /** 获取最新日期的价格数据 */
  async loadLatestPriceData(): Promise<{
    date: string;
    sources: string[];
    quality: QualityMetrics;
    entries: Record<string, UnifiedPriceEntry>;
  } | null> {
    // 按日期降序排列，优先加载最新数据
    const knownDates = [
      '2026-05-24', '2026-05-23', '2026-05-22', '2026-05-21', '2026-05-20',
      '2026-05-19', '2026-05-18', '2026-05-17', '2026-05-16', '2026-05-15',
      '2026-05-12', '2026-05-10', '2026-05-08', '2026-05-05', '2026-04-28',
      '2026-04-25', '2026-04-20', '2026-03-23', '2026-03-20', '2026-03-13',
      '2026-03-12', '2026-03-11', '2026-03-10', '2026-03-09', '2026-03-06',
      '2026-03-05', '2026-03-04', '2026-03-03', '2026-03-02', '2026-02-11',
      '2026-02-10', '2026-02-09', '2026-02-06', '2026-02-05', '2026-02-04',
      '2026-02-03'
    ];

    for (const dateStr of knownDates) {
      const data = await this.loadPriceData(dateStr);
      if (data && Object.keys(data.entries).length > 0) {
        return data;
      }
    }

    return null;
  },

  /** 获取价格快照（从本地数据） */
  async loadSnapshot(): Promise<PriceSnapshotEntry[]> {
    const data = await this.loadLatestPriceData();
    if (!data) return [];

    const displaySkus = [
      'FB-WG-95', 'FB-WG-90', 'FB-WG-80',
      'FB-WD-95', 'FB-WD-90', 'FB-WD-80', 'FB-WD-70',
      'FB-GD-90', 'FB-GD-80',
      'FB-GG-90', 'FB-GG-80',
    ];

    return displaySkus
      .filter(sku => data.entries[sku])
      .map(sku => {
        const entry = data.entries[sku];
        // 优先使用我们的报价，回退到 unitPrice
        const price = entry.ourPrice || entry.unitPrice;
        const change = entry.sevenDayFluctuation || 0;
        return {
          sku,
          standard: entry.standard,
          standardName: STANDARD_NAMES[entry.standard] || '',
          featherType: entry.featherType,
          featherTypeName: FEATHER_TYPE_NAMES[entry.featherType] || '',
          specification: entry.specification,
          price: entry.price,
          unitPrice: price,  // 使用我们的报价
          change,
          trend: change > 0 ? 'up' as const : change < 0 ? 'down' as const : 'stable' as const,
          source: entry.source,
          date: data.date,
        };
      });
  },

  /** 获取价格趋势（从本地多个日期数据） */
  async loadTrend(
    standard: string,
    featherType: string,
    specification: number,
    days: number = 30
  ): Promise<PriceTrendPoint[]> {
    // 按日期降序排列（最新的在前）
    // 注意：2026-05-22 有三源数据，优先使用
    const knownDates = [
      '2026-05-22', '2026-05-23', '2026-05-21', '2026-05-20', '2026-05-19',
      '2026-05-18', '2026-05-17', '2026-05-16', '2026-05-15', '2026-05-12',
      '2026-05-10', '2026-05-08', '2026-05-05', '2026-04-28', '2026-04-25',
      '2026-04-20', '2026-03-23', '2026-03-20', '2026-03-13', '2026-03-12',
      '2026-03-11', '2026-03-10', '2026-03-09', '2026-03-06', '2026-03-05',
      '2026-03-04', '2026-03-03', '2026-03-02', '2026-02-11', '2026-02-10',
      '2026-02-09', '2026-02-06', '2026-02-05', '2026-02-04', '2026-02-03'
    ];

    const sku = generateSku(standard, featherType, specification);
    const trendData: PriceTrendPoint[] = [];

    for (const dateStr of knownDates.slice(0, days)) {
      const data = await this.loadPriceData(dateStr);
      if (data && data.entries[sku]) {
        const entry = data.entries[sku];
        // 优先使用我们的报价
        const price = entry.ourPrice || entry.unitPrice;
        trendData.push({
          date: dateStr,
          price: entry.price,
          unitPrice: price,
          change: entry.sevenDayFluctuation || 0,
        });
      }
    }

    return trendData; // Already in chronological order (newest first)
  },

  /** 加载新闻数据 */
  async loadNews(category?: string): Promise<{ total: number; items: NewsItem[] }> {
    try {
      const res = await fetch('/data/news.json');
      if (!res.ok) return { total: 0, items: [] };
      const data = await res.json();
      let items = data.items || [];
      if (category) {
        items = items.filter((n: NewsItem) => n.category === category);
      }
      return { total: items.length, items };
    } catch {
      return { total: 0, items: [] };
    }
  },

  /** 加载知识数据 */
  async loadKnowledge(category?: string): Promise<KnowledgeItem[]> {
    try {
      const res = await fetch('/data/knowledge.json');
      if (!res.ok) return [];
      const data = await res.json();
      let items = data.items || [];
      if (category) {
        items = items.filter((k: KnowledgeItem) => k.category === category);
      }
      return items;
    } catch {
      return [];
    }
  },
};
