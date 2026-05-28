// 羽绒行业全能信息助手 - 类型定义

// ═══════════════════════════════════════════════════
// 价格相关类型
// ═══════════════════════════════════════════════════

/** 羽绒品种 */
export type DownCategory = '白鹅绒' | '灰鹅绒' | '白鸭绒' | '灰鸭绒' | '混合绒' | '原料绒' | '原料毛';

/** 标准 */
export type Standard = '国标' | '服装标' | '寝具标' | '欧标' | '美标' | '日标' | '水洗标' | '原料绒' | '原料毛';

/** 数据来源 */
export type DataSource = '羽绒金网' | '中国羽绒信息网' | '唐贸羽绒城';

/** 价格条目 */
export interface PriceEntry {
  id: string;
  category: DownCategory;
  spec: string;          // 绒子含量 如 "95%"
  standard: Standard;
  price: number;         // 元/kg
  change: number;        // 涨跌金额
  changePercent: number; // 涨跌百分比
  source: DataSource;
  date: string;          // YYYY-MM-DD
  updatedAt: string;     // HH:mm
  // 我们的报价（核心）
  ourPrice?: number;     // 我们的报价 (元/kg)
  algorithm?: string;    // 算法: "three_source_avg" | "two_source_avg" | "single_source" | "no_data"
  sourceCount?: number;  // 数据源数量
  sourcePrices?: Record<string, {
    unitPrice: number;
    date: string;
    sevenDayFluctuation: number;
    isFallback?: boolean;
    fallbackReason?: string;
    previousUnitPrice?: number | null;
    dayChangePct?: number | null;
    isOutlier?: boolean;
  }>;
}

/** 价格快照 */
export interface PriceSnapshot {
  date: string;
  entries: PriceEntry[];
}

/** 价格趋势数据点 */
export interface PriceTrendPoint {
  date: string;
  price: number;
  volume?: number;
}

// ═══════════════════════════════════════════════════
// 新闻相关类型
// ═══════════════════════════════════════════════════

/** 新闻类别 */
export type NewsCategory = '行业动态' | '市场分析' | '科技前沿' | '政策法规' | '上下游动态' | '品牌资讯';

/** 新闻条目 */
export interface NewsItem {
  id: string;
  title: string;
  excerpt: string;
  content?: string;
  category: NewsCategory;
  source: string;
  sourceUrl?: string;
  publishedAt: string;
  imageUrl?: string;
  tags: string[];
  relevanceScore?: number;   // AI 评分
  qualityScore?: number;
  sentimentScore?: number;   // 情感分 -1~1
  impactDirection?: '利多' | '利空' | '中性' | string;
  impactIntensity?: '强' | '中' | '弱' | string;
  impactTargets?: string[] | string;
  eventType?: string;
}

// ═══════════════════════════════════════════════════
// 采购建议类型
// ═══════════════════════════════════════════════════

/** 建议级别 */
export type AdviceLevel = '买入' | '观望' | '谨慎' | '回避';

/** 采购建议 */
export interface PurchaseAdvice {
  id: string;
  category: DownCategory;
  spec: string;
  level: AdviceLevel;
  title: string;
  summary: string;
  analysis: string;
  targetPrice?: number;
  currentPrice: number;
  validUntil: string;
  createdAt: string;
}

// ═══════════════════════════════════════════════════
// 专业知识类型
// ═══════════════════════════════════════════════════

/** 知识类别 */
export type KnowledgeCategory = '行业标准' | '技术资料' | '政策法规' | '检测方法' | '加工工艺';

/** 知识条目 */
export interface KnowledgeItem {
  id: string;
  title: string;
  content: string;
  category: KnowledgeCategory;
  tags: string[];
  source?: string;
  updatedAt: string;
}

// ═══════════════════════════════════════════════════
// 通用类型
// ═══════════════════════════════════════════════════

/** 筛选条件 */
export interface FilterState {
  standards: Standard[];
  categories: DownCategory[];
  sources: DataSource[];
  dateRange: {
    start: string;
    end: string;
  };
}

/** API 响应 */
export interface ApiResponse<T> {
  data: T;
  success: boolean;
  message?: string;
  timestamp: number;
}

/** 分页信息 */
export interface Pagination {
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
}

/** 主题类型 */
export type ThemeMode = 'light' | 'dark' | 'system';
