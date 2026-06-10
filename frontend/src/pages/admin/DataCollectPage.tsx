import { useSearchParams } from 'react-router-dom';
import { cn } from '../../utils';
import { PriceCollectTab } from './PriceCollectTab';
import { InfoCollectTab } from './InfoCollectTab';
import { KnowledgeCollectTab } from './KnowledgeCollectTab';

type TabKey = 'price' | 'info' | 'knowledge';

const TABS: { key: TabKey; label: string; description: string }[] = [
  { key: 'price', label: '价格采集', description: '简单稳定，几乎不需要人工介入' },
  { key: 'info', label: '信息采集', description: 'AI行为观察 + 轻量反馈' },
  { key: 'knowledge', label: '知识采集', description: 'AI自动转化 + 人工确认' },
];

export function DataCollectPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const activeTab = (searchParams.get('tab') as TabKey) || 'info';

  const setTab = (key: TabKey) => {
    setSearchParams({ tab: key });
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-text">数据采集</h1>
        <p className="text-sm text-text-muted mt-1">
          观察AI采集行为，轻量反馈帮助AI优化
        </p>
      </div>

      {/* Tab导航 */}
      <div className="bg-surface rounded-lg border border-border overflow-hidden">
        <div className="flex border-b border-border">
          {TABS.map((tab) => (
            <button
              key={tab.key}
              onClick={() => setTab(tab.key)}
              className={cn(
                'flex-1 px-4 py-3 text-sm font-medium transition-fast relative',
                activeTab === tab.key
                  ? 'text-primary'
                  : 'text-text-muted hover:text-text-secondary'
              )}
            >
              {tab.label}
              <span className="block text-xs font-normal text-text-muted mt-0.5">{tab.description}</span>
              {activeTab === tab.key && (
                <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-primary" />
              )}
            </button>
          ))}
        </div>

        {/* Tab内容 */}
        <div className="p-6">
          {activeTab === 'price' && <PriceCollectTab />}
          {activeTab === 'info' && <InfoCollectTab />}
          {activeTab === 'knowledge' && <KnowledgeCollectTab />}
        </div>
      </div>
    </div>
  );
}
