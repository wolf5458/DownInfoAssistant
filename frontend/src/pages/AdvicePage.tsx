// 采购建议页面

import { useState } from 'react';
import { Chip } from '../components/price';

interface Advice {
  id: string;
  type: 'recommend' | 'warning' | 'insight';
  title: string;
  content: string;
  category: string;
  priority: 'high' | 'medium' | 'low';
  createdAt: string;
  actionable?: boolean;
}

const mockAdvices: Advice[] = [
  {
    id: '1',
    type: 'recommend',
    title: '白鸭绒90%：逢低适量采购',
    content: '当前白鸭绒90%价格处于近30日相对低位（¥461/kg），较上月同期下降2.3%。根据历史季节性规律，5-6月为淡季尾声，建议在价格回落期适量采购，为下半年旺季备货。建议采购量：月均用量的20-30%。',
    category: '白鸭绒',
    priority: 'high',
    createdAt: '2026-05-22',
    actionable: true,
  },
  {
    id: '2',
    type: 'warning',
    title: '白鹅绒95%：建议观望',
    content: '白鹅绒95%价格连续3周上涨，当前¥1,041/kg为近90日最高点。上游养殖端存栏量下降，供给偏紧格局短期难以改变。建议暂缓大额采购，关注6月养殖端补栏情况，待价格回调后再行决策。',
    category: '白鹅绒',
    priority: 'high',
    createdAt: '2026-05-22',
    actionable: true,
  },
  {
    id: '3',
    type: 'insight',
    title: '灰鸭绒与白鸭绒价差收窄',
    content: '近两周灰鸭绒与白鸭绒价差从¥15/kg收窄至¥8/kg，主要因下游羽绒服品牌对灰鸭绒接受度提升。若价差继续收窄至¥5以内，可考虑增加灰鸭绒采购比例以降低成本。',
    category: '灰鸭绒',
    priority: 'medium',
    createdAt: '2026-05-21',
  },
  {
    id: '4',
    type: 'insight',
    title: '出口订单回暖信号',
    content: '据海关数据，4月羽绒出口量环比增长8%，其中对欧出口增长12%。出口回暖可能带动国内价格上行，建议关注出口企业采购动态，提前锁定部分货源。',
    category: '市场',
    priority: 'medium',
    createdAt: '2026-05-20',
  },
  {
    id: '5',
    type: 'recommend',
    title: '鹅绒采购可关注匈牙利货源',
    content: '匈牙利鹅绒品质优良，当前进口价格较国产低约5-8%。若采购量较大（>500kg），可考虑进口渠道。需注意进口周期（约30-45天）及汇率波动风险。',
    category: '白鹅绒',
    priority: 'low',
    createdAt: '2026-05-19',
  },
];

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

export function AdvicePage() {
  const [filter, setFilter] = useState<'all' | 'recommend' | 'warning' | 'insight'>('all');
  const [categoryFilter, setCategoryFilter] = useState<string>('全部');

  const categories = ['全部', '白鸭绒', '白鹅绒', '灰鸭绒', '市场'];

  const filteredAdvices = mockAdvices.filter(advice => {
    if (filter !== 'all' && advice.type !== filter) return false;
    if (categoryFilter !== '全部' && advice.category !== categoryFilter) return false;
    return true;
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="font-display text-3xl text-text">采购建议</h1>
        <span className="text-sm text-text-muted">
          基于 AI 分析 · 更新于 {new Date().toLocaleDateString('zh-CN')}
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
        {filteredAdvices.map((advice) => (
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
                <div className="flex items-center gap-2 mb-2">
                  <span className={`text-xs px-2 py-0.5 rounded font-medium ${priorityColors[advice.priority]}`}>
                    {advice.priority === 'high' ? '高优先' : advice.priority === 'medium' ? '中优先' : '低优先'}
                  </span>
                  <span className="text-xs text-text-muted">{advice.category}</span>
                  <span className="text-xs text-text-muted">{advice.createdAt}</span>
                </div>
                <h3 className="font-heading text-lg font-bold text-text mb-2">{advice.title}</h3>
                <p className="text-sm text-text-secondary leading-relaxed">{advice.content}</p>

                {/* 操作按钮 */}
                {advice.actionable && (
                  <div className="mt-4 flex gap-2">
                    <button className="px-4 py-2 rounded-md bg-primary text-white text-sm font-medium hover:bg-primary-dark transition-fast">
                      查看详情
                    </button>
                    <button className="px-4 py-2 rounded-md border border-border text-text-secondary text-sm font-medium hover:border-primary hover:text-primary transition-fast">
                      忽略
                    </button>
                  </div>
                )}
              </div>
            </div>
          </article>
        ))}
      </div>

      {/* AI 分析说明 */}
      <div className="bg-primary/5 rounded-lg border border-primary/20 p-5">
        <div className="flex items-start gap-3">
          <svg className="w-5 h-5 text-primary flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <div>
            <h4 className="font-heading font-semibold text-text mb-1">AI 分析说明</h4>
            <p className="text-sm text-text-secondary">
              以上建议基于历史价格数据、季节性规律、供需关系及市场动态综合分析生成。
              建议仅供参考，实际采购决策请结合企业具体情况及专业判断。
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
