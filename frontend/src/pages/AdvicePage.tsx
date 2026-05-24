// 采购建议页面 - 增强版
// 包含多维度分析、图表可视化、新闻关联

import { useState, useEffect } from 'react';
import { Chip } from '../components/price';

interface ChartData {
  sku: string;
  dates: string[];
  prices: number[];
  fluctuations: number[];
}

interface Analysis {
  seasonal?: {
    season: string;
    position: string;
    analysis: string;
    reference_range: [number, number];
  };
  trend?: {
    trend: string;
    slope: number;
    volatility: number;
    recent_high: number;
    recent_low: number;
    avg_price: number;
  };
  current_price?: number;
  yoy_change?: number;
}

interface Advice {
  id: string;
  type: 'recommend' | 'warning' | 'insight';
  title: string;
  content: string;
  category: string;
  priority: 'high' | 'medium' | 'low';
  createdAt: string;
  actionable?: boolean;
  reasons?: string[];
  sku?: string;
  target_price?: number;
  risk_level?: 'low' | 'medium' | 'high';
  action_items?: string[];
  chart_data?: ChartData;
  analysis?: Analysis;
  key_factors?: string[];
  related_news?: Array<{ title: string; source: string; date: string }>;
}

const typeIcons = {
  recommend: (
    <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
    </svg>
  ),
  warning: (
    <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
    </svg>
  ),
  insight: (
    <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 11-7.072 0l1.172-1.171a4 4 0 015.656 0l1.172 1.171z" />
    </svg>
  ),
};

const typeColors = {
  recommend: 'text-up bg-up/10',
  warning: 'text-down bg-down/10',
  insight: 'text-primary bg-primary/10',
};

const priorityColors = {
  high: 'bg-down text-white',
  medium: 'bg-accent text-white',
  low: 'bg-neutral text-white',
};

const riskColors = {
  low: 'text-up bg-up/10',
  medium: 'text-amber-600 bg-amber-100',
  high: 'text-down bg-down/10',
};

// 简易折线图组件
function MiniChart({ data, height = 60 }: { data: ChartData; height?: number }) {
  if (!data || !data.prices || data.prices.length === 0) {
    return <div className="text-xs text-text-muted">暂无图表数据</div>;
  }

  const prices = data.prices.filter(p => p > 0);
  if (prices.length === 0) {
    return <div className="text-xs text-text-muted">暂无有效数据</div>;
  }

  const max = Math.max(...prices);
  const min = Math.min(...prices);
  const range = max - min || 1;
  const width = 100;
  const pointWidth = width / (prices.length - 1 || 1);

  const points = prices.map((price, i) => {
    const x = i * pointWidth;
    const y = height - ((price - min) / range) * (height - 10) - 5;
    return `${x},${y}`;
  }).join(' ');

  const trend = prices[prices.length - 1] > prices[0] ? 'up' : prices[prices.length - 1] < prices[0] ? 'down' : 'stable';
  const trendColor = trend === 'up' ? '#2D6A4F' : trend === 'down' ? '#B5383B' : '#6B7280';

  return (
    <div className="relative">
      <svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none">
        <polyline
          fill="none"
          stroke={trendColor}
          strokeWidth="2"
          points={points}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <div className="flex justify-between text-xs text-text-muted mt-1">
        <span>¥{min.toFixed(0)}</span>
        <span className="font-medium" style={{ color: trendColor }}>
          {trend === 'up' ? '↑' : trend === 'down' ? '↓' : '→'} {((prices[prices.length - 1] - prices[0]) / prices[0] * 100).toFixed(1)}%
        </span>
        <span>¥{max.toFixed(0)}</span>
      </div>
    </div>
  );
}

// 分析详情组件
function AnalysisCard({ analysis }: { analysis: Analysis }) {
  if (!analysis) return null;

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-4 pt-4 border-t border-border">
      {/* 当前价格 */}
      {analysis.current_price && (
        <div className="text-center">
          <div className="text-xs text-text-muted mb-1">当前价格</div>
          <div className="font-heading font-bold text-lg text-text">
            ¥{analysis.current_price.toFixed(0)}
          </div>
        </div>
      )}

      {/* 同比变化 */}
      {analysis.yoy_change !== undefined && (
        <div className="text-center">
          <div className="text-xs text-text-muted mb-1">同比</div>
          <div className={`font-heading font-bold text-lg ${analysis.yoy_change > 0 ? 'text-up' : analysis.yoy_change < 0 ? 'text-down' : 'text-text-muted'}`}>
            {analysis.yoy_change > 0 ? '+' : ''}{analysis.yoy_change.toFixed(1)}%
          </div>
        </div>
      )}

      {/* 季节性 */}
      {analysis.seasonal && (
        <div className="text-center">
          <div className="text-xs text-text-muted mb-1">季节</div>
          <div className="font-heading font-bold text-lg text-text">
            {analysis.seasonal.season}
          </div>
          <div className="text-xs text-text-muted">{analysis.seasonal.position}</div>
        </div>
      )}

      {/* 趋势 */}
      {analysis.trend && (
        <div className="text-center">
          <div className="text-xs text-text-muted mb-1">趋势</div>
          <div className={`font-heading font-bold text-lg ${
            analysis.trend.trend.includes('上涨') ? 'text-up' :
            analysis.trend.trend.includes('下跌') ? 'text-down' : 'text-text-muted'
          }`}>
            {analysis.trend.trend}
          </div>
          <div className="text-xs text-text-muted">波动 {analysis.trend.volatility.toFixed(1)}%</div>
        </div>
      )}
    </div>
  );
}

export function AdvicePage() {
  const [advices, setAdvices] = useState<Advice[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<'all' | 'recommend' | 'warning' | 'insight'>('all');
  const [categoryFilter, setCategoryFilter] = useState<string>('全部');
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => {
    async function fetchAdvices() {
      try {
        setLoading(true);
        const res = await fetch('/api/advice');
        if (!res.ok) throw new Error('获取采购建议失败');
        const data = await res.json();
        setAdvices(data);
        setError(null);
      } catch (e) {
        setError(e instanceof Error ? e.message : '获取数据失败');
      } finally {
        setLoading(false);
      }
    }
    fetchAdvices();
  }, []);

  const categories = ['全部', ...new Set(advices.map(a => a.category))];

  const filteredAdvices = advices.filter(advice => {
    if (filter !== 'all' && advice.type !== filter) return false;
    if (categoryFilter !== '全部' && advice.category !== categoryFilter) return false;
    return true;
  });

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="text-text-muted">加载中...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-down/10 border border-down/20 rounded-lg p-6 text-center">
        <p className="text-down">{error}</p>
        <button
          onClick={() => window.location.reload()}
          className="mt-4 px-4 py-2 bg-primary text-white rounded-md hover:bg-primary-dark transition-fast"
        >
          重试
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="font-display text-3xl text-text">采购建议</h1>
        <span className="text-sm text-text-muted">
          基于 AI 多维度分析 · 更新于 {new Date().toLocaleDateString('zh-CN')}
        </span>
      </div>

      {/* 筛选器 */}
      <div className="flex flex-wrap gap-4 items-center">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-text-muted font-medium">类型</span>
          <Chip label="全部" active={filter === 'all'} onClick={() => setFilter('all')} />
          <Chip label="建议" active={filter === 'recommend'} onClick={() => setFilter('recommend')} />
          <Chip label="预警" active={filter === 'warning'} onClick={() => setFilter('warning')} />
          <Chip label="洞察" active={filter === 'insight'} onClick={() => setFilter('insight')} />
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-text-muted font-medium">品类</span>
          {categories.map((cat) => (
            <Chip key={cat} label={cat} active={categoryFilter === cat} onClick={() => setCategoryFilter(cat)} />
          ))}
        </div>
      </div>

      {/* 建议列表 */}
      <div className="space-y-4">
        {filteredAdvices.map((advice) => {
          const isExpanded = expandedId === advice.id;

          return (
            <article
              key={advice.id}
              className="bg-surface rounded-lg border border-border p-5 shadow-sm hover:shadow-md transition-normal"
            >
              <div className="flex items-start gap-4">
                {/* 类型图标 */}
                <div className={`flex-shrink-0 p-2 rounded-lg ${typeColors[advice.type]}`}>
                  {typeIcons[advice.type]}
                </div>

                {/* 内容 */}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-2 flex-wrap">
                    <span className={`text-xs px-2 py-0.5 rounded font-medium ${priorityColors[advice.priority]}`}>
                      {advice.priority === 'high' ? '高优先' : advice.priority === 'medium' ? '中优先' : '低优先'}
                    </span>
                    <span className="text-xs text-text-muted">{advice.category}</span>
                    {advice.risk_level && (
                      <span className={`text-xs px-2 py-0.5 rounded ${riskColors[advice.risk_level]}`}>
                        风险: {advice.risk_level === 'low' ? '低' : advice.risk_level === 'medium' ? '中' : '高'}
                      </span>
                    )}
                    {advice.target_price && (
                      <span className="text-xs px-2 py-0.5 rounded bg-primary/10 text-primary">
                        目标价: ¥{advice.target_price}
                      </span>
                    )}
                    <span className="text-xs text-text-muted">{advice.createdAt}</span>
                  </div>

                  <h3 className="font-heading text-lg font-bold text-text mb-2">{advice.title}</h3>
                  <p className="text-sm text-text-secondary leading-relaxed">{advice.content}</p>

                  {/* 原因列表 */}
                  {advice.reasons && advice.reasons.length > 0 && (
                    <div className="mt-3">
                      <div className="text-xs font-medium text-text-muted mb-1">分析依据:</div>
                      <div className="flex flex-wrap gap-2">
                        {advice.reasons.map((reason, i) => (
                          <span key={i} className="text-xs px-2 py-1 rounded bg-border text-text-secondary">
                            {reason}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* 关键因素 */}
                  {advice.key_factors && advice.key_factors.length > 0 && (
                    <div className="mt-3">
                      <div className="text-xs font-medium text-text-muted mb-1">关键因素:</div>
                      <div className="flex flex-wrap gap-2">
                        {advice.key_factors.map((factor, i) => (
                          <span key={i} className="text-xs px-2 py-1 rounded bg-primary/10 text-primary">
                            {factor}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* 相关新闻 */}
                  {advice.related_news && advice.related_news.length > 0 && (
                    <div className="mt-3 p-3 bg-border/30 rounded-lg">
                      <div className="text-xs font-medium text-text-muted mb-2">相关新闻:</div>
                      <div className="space-y-1">
                        {advice.related_news.map((news, i) => (
                          <div key={i} className="text-xs text-text-secondary">
                            <span className="text-text">•</span> {news.title}
                            <span className="text-text-muted ml-1">({news.source})</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* 多维度分析数据 */}
                  {advice.analysis && <AnalysisCard analysis={advice.analysis} />}

                  {/* 展开查看图表 */}
                  {advice.chart_data && advice.chart_data.prices.length > 0 && (
                    <div className="mt-4">
                      <button
                        onClick={() => setExpandedId(isExpanded ? null : advice.id)}
                        className="text-xs text-primary hover:text-primary-dark transition-fast flex items-center gap-1"
                      >
                        {isExpanded ? '收起图表' : '查看价格走势图'}
                        <svg className={`w-4 h-4 transition-transform ${isExpanded ? 'rotate-180' : ''}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                        </svg>
                      </button>

                      {isExpanded && (
                        <div className="mt-3 p-4 bg-border/20 rounded-lg">
                          <div className="text-xs font-medium text-text-muted mb-2">
                            {advice.sku} 近30日价格走势
                          </div>
                          <MiniChart data={advice.chart_data} height={80} />
                        </div>
                      )}
                    </div>
                  )}

                  {/* 操作建议 */}
                  {advice.action_items && advice.action_items.length > 0 && (
                    <div className="mt-4 p-3 bg-up/5 border border-up/20 rounded-lg">
                      <div className="text-xs font-medium text-up mb-2">操作建议:</div>
                      <ul className="space-y-1">
                        {advice.action_items.map((item, i) => (
                          <li key={i} className="text-sm text-text-secondary flex items-start gap-2">
                            <span className="text-up">✓</span>
                            {item}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </div>
            </article>
          );
        })}
      </div>

      {/* AI 分析说明 */}
      <div className="bg-primary/5 rounded-lg border border-primary/20 p-5">
        <div className="flex items-start gap-3">
          <svg className="w-5 h-5 text-primary flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <div>
            <h4 className="font-heading font-semibold text-text mb-1">AI 多维度分析说明</h4>
            <p className="text-sm text-text-secondary">
              以上建议基于多维度综合分析：历史价格趋势、季节性规律、同比数据、供需关系及行业新闻事件。
              图表展示近30日价格走势，帮助您直观判断市场方向。
              建议仅供参考，实际采购决策请结合企业具体情况及专业判断。
            </p>
          </div>
        </div>
      </div>

      {/* 无数据提示 */}
      {filteredAdvices.length === 0 && (
        <div className="text-center py-12">
          <p className="text-text-muted">暂无相关建议</p>
        </div>
      )}
    </div>
  );
}
