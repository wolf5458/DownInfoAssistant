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

  /** 获取各数据源最新日期（用于显示数据时效） */
  async getFreshness(): Promise<{ latest: string | null; sources: { key: string; label: string; latest_date: string }[] }> {
    const res = await fetch(`${API_BASE}/api/prices/sources/freshness`);
    if (!res.ok) return { latest: null, sources: [] };
    return await res.json();
  },

  /** 获取可用的标准、品类、规格选项（用于品类对比页面的联动选择） */
  async getOptions(): Promise<{
    standards: Record<string, Record<string, number[]>>;  // standard -> featherType -> specs
    rawMaterials: Record<string, string[]>;  // rawType -> regions
    standardNames: Record<string, string>;
    featherTypeNames: Record<string, string>;
  }> {
    const res = await fetch(`${API_BASE}/api/prices/options`);
    if (!res.ok) throw new Error('获取选项数据失败');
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

// 后端分类 → 前端中文分类映射
const CATEGORY_MAP: Record<string, string> = {
  policy: '政策法规',
  brand: '品牌资讯',
  market: '市场分析',
  tech: '科技前沿',
  industry: '行业动态',
};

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
    days?: number;
    search?: string;
    useCollector?: boolean;
  }): Promise<{ total: number; items: NewsItem[] }> {
    const searchParams = new URLSearchParams();
    if (params?.category) searchParams.set('category', params.category);
    if (params?.source) searchParams.set('source', params.source);
    if (params?.limit) searchParams.set('limit', String(params.limit));
    if (params?.offset) searchParams.set('offset', String(params.offset));
    if (params?.maxAgeHours) searchParams.set('maxAgeHours', String(params.maxAgeHours));
    if (params?.minQuality !== undefined) searchParams.set('minQuality', String(params.minQuality));
    if (params?.minRelevance !== undefined) searchParams.set('minRelevance', String(params.minRelevance));
    if (params?.days) searchParams.set('days', String(params.days));
    if (params?.search) searchParams.set('search', params.search);
    if (params?.useCollector) searchParams.set('useCollector', 'true');

    const res = await fetch(`${API_BASE}/api/news?${searchParams}`);
    if (!res.ok) return { total: 0, items: [] };
    const data = await res.json();

    // 映射后端字段到前端 NewsItem 格式
    const items: NewsItem[] = (data.items ?? []).map((item: Record<string, unknown>) => {
      const rawCategory = String(item.category ?? '');
      const num = (v: unknown) => (typeof v === 'number' ? v : undefined);
      const str = (v: unknown) => (typeof v === 'string' && v ? v : undefined);
      return {
        id: String(item.id ?? ''),
        title: String(item.title ?? ''),
        excerpt: String(item.summary ?? item.excerpt ?? ''),
        content: item.content as string | undefined,
        category: CATEGORY_MAP[rawCategory] ?? (rawCategory || '行业动态'),
        source: String(item.source ?? ''),
        sourceUrl: String(item.url ?? item.sourceUrl ?? ''),
        publishedAt: String(item.publishedAt ?? ''),
        tags: Array.isArray(item.tags) ? item.tags as string[] : [],
        relevanceScore: num(item.relevanceScore),
        qualityScore: num(item.qualityScore),
        sentimentScore: num(item.sentimentScore),
        impactDirection: str(item.impactDirection) as NewsItem['impactDirection'],
        impactIntensity: str(item.impactIntensity) as NewsItem['impactIntensity'],
        impactTargets: Array.isArray(item.impactTargets) ? item.impactTargets as string[] : undefined,
        eventType: str(item.eventType),
      };
    });

    return { total: data.total ?? items.length, items };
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
