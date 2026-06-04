import { useEffect, useState } from 'react';

const CONFIG_GROUPS = {
  ai: {
    label: 'AI 服务配置',
    keys: ['AI_BASE_URL', 'AI_MODEL', 'AI_API_KEY'] as const,
  },
  push: {
    label: '价格预警推送',
    keys: [
      'SMTP_HOST', 'SMTP_PORT', 'SMTP_USER', 'SMTP_PASS',
      'ALERT_EMAIL_TO', 'WECHAT_WEBHOOK_URL', 'PRICE_ALERT_THRESHOLD',
    ] as const,
  },
  pipeline: {
    label: '实时管道参数',
    keys: [
      'NEWS_FRESH_HOURS', 'NEWS_FRESH_LIMIT',
      'NEWS_FRESH_MIN_RELEVANCE', 'NEWS_FRESH_MIN_QUALITY',
      'NEWS_AI_ENRICH_LIMIT',
      'NEWS_HEALTH_MIN_ITEMS', 'NEWS_HEALTH_MIN_SOURCES', 'NEWS_HEALTH_REQUIRE_WECHAT',
      'NEWS_SOURCE_STALE_DAYS', 'NEWS_SOURCE_FAILURE_THRESHOLD', 'NEWS_SOURCE_MIN_QUALITY',
    ] as const,
  },
  price: {
    label: '价格算法参数',
    keys: [
      'PRICE_ALGORITHM_VERSION', 'PRICE_OUTLIER_DAY_CHANGE_THRESHOLD',
      'PRICE_MISSING_SOURCE_FALLBACK_DAYS', 'PRICE_EXPECTED_SOURCE_LOOKBACK_DAYS',
    ] as const,
  },
} as const;

const PASSWORD_KEYS = new Set(['AI_API_KEY', 'SMTP_PASS']);

export function SystemSettingsPage() {
  const [values, setValues] = useState<Record<string, string>>({});
  const [loaded, setLoaded] = useState(false);
  const [saving, setSaving] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    const headers: Record<string, string> = {};
    const token = localStorage.getItem('admin_token');
    if (token) headers['Authorization'] = `Bearer ${token}`;
    fetch('/api/admin/config', { headers })
      .then(r => { if (r.status === 401) { localStorage.removeItem('admin_token'); window.location.reload(); return null; } return r.json(); })
      .then(data => {
        if (data?.values) {
          const v: Record<string, string> = {};
          for (const [k, val] of Object.entries(data.values)) v[k] = String(val);
          setValues(v);
        }
        setLoaded(true);
      })
      .catch(() => setLoaded(true));
  }, []);

  const handleSave = async (groupKey: keyof typeof CONFIG_GROUPS) => {
    setSaving(groupKey);
    setMessage(null);
    try {
      const payload: Record<string, string> = {};
      for (const key of CONFIG_GROUPS[groupKey].keys) {
        if (values[key] && !PASSWORD_KEYS.has(key)) payload[key] = values[key];
        if (values[key] && PASSWORD_KEYS.has(key) && values[key] !== '****') payload[key] = values[key];
      }
      const headers: Record<string, string> = { 'Content-Type': 'application/json' };
      const token = localStorage.getItem('admin_token');
      if (token) headers['Authorization'] = `Bearer ${token}`;
      const res = await fetch('/api/admin/config', {
        method: 'PUT',
        headers,
        body: JSON.stringify(payload),
      });
      if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.detail || '保存失败'); }
      setMessage(`${CONFIG_GROUPS[groupKey].label}已保存到 .env.local（重启后端后生效）`);
      setTimeout(() => setMessage(null), 5000);
    } catch (e) { setMessage(e instanceof Error ? e.message : '保存失败'); }
    finally { setSaving(null); }
  };

  const handleSaveAi = () => handleSave('ai');
  const handleSavePush = () => handleSave('push');
  const handleSavePipeline = () => handleSave('pipeline');
  const handleSavePrice = () => handleSave('price');

  const inputClass = 'w-full px-4 py-2 rounded-md border border-border bg-surface text-text';
  const labelClass = 'block text-sm font-medium text-text mb-1';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-text">系统设置</h1>
        <p className="text-sm text-text-muted mt-1">配置 AI 服务、推送渠道、管道参数和价格算法</p>
      </div>

      {message && (
        <div className="bg-up/10 border border-up/20 rounded-lg p-4 text-sm text-up">{message}</div>
      )}

      {/* AI 配置 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">AI 服务配置</h2>
        {!loaded ? <p className="text-sm text-text-muted">加载中...</p> : (
          <div className="space-y-4">
            <div>
              <label className={labelClass}>AI API Base URL</label>
              <input className={inputClass} value={values['AI_BASE_URL'] || ''} onChange={e => setValues({ ...values, AI_BASE_URL: e.target.value })} placeholder="https://chatapi.stepfun.com/chatapi/v1" />
            </div>
            <div>
              <label className={labelClass}>AI 模型</label>
              <input className={inputClass} value={values['AI_MODEL'] || ''} onChange={e => setValues({ ...values, AI_MODEL: e.target.value })} placeholder="step-3.5-flash" />
            </div>
            <div>
              <label className={labelClass}>API Key</label>
              <input type="password" className={inputClass} value={values['AI_API_KEY'] || ''} onChange={e => setValues({ ...values, AI_API_KEY: e.target.value })} placeholder="sk-..." />
            </div>
            <button onClick={handleSaveAi} disabled={saving !== null} className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50">
              {saving === 'ai' ? '保存中...' : '保存 AI 配置'}
            </button>
          </div>
        )}
      </div>

      {/* 推送配置 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">价格预警推送</h2>
        {!loaded ? <p className="text-sm text-text-muted">加载中...</p> : (
          <div className="space-y-4">
            <div>
              <label className={labelClass}>预警阈值 (%)</label>
              <input type="number" step="0.1" className={inputClass} value={values['PRICE_ALERT_THRESHOLD'] || ''} onChange={e => setValues({ ...values, PRICE_ALERT_THRESHOLD: e.target.value })} />
              <p className="text-xs text-text-muted mt-1">价格涨跌幅超过此阈值时触发预警</p>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div><label className={labelClass}>SMTP 服务器</label><input className={inputClass} value={values['SMTP_HOST'] || ''} onChange={e => setValues({ ...values, SMTP_HOST: e.target.value })} /></div>
              <div><label className={labelClass}>端口</label><input className={inputClass} value={values['SMTP_PORT'] || ''} onChange={e => setValues({ ...values, SMTP_PORT: e.target.value })} /></div>
              <div><label className={labelClass}>发件邮箱</label><input className={inputClass} value={values['SMTP_USER'] || ''} onChange={e => setValues({ ...values, SMTP_USER: e.target.value })} /></div>
              <div><label className={labelClass}>授权码/密码</label><input type="password" className={inputClass} value={values['SMTP_PASS'] || ''} onChange={e => setValues({ ...values, SMTP_PASS: e.target.value })} /></div>
              <div className="md:col-span-2"><label className={labelClass}>收件邮箱</label><input className={inputClass} value={values['ALERT_EMAIL_TO'] || ''} onChange={e => setValues({ ...values, ALERT_EMAIL_TO: e.target.value })} /></div>
            </div>
            <div>
              <label className={labelClass}>企业微信 Webhook URL</label>
              <input className={inputClass} value={values['WECHAT_WEBHOOK_URL'] || ''} onChange={e => setValues({ ...values, WECHAT_WEBHOOK_URL: e.target.value })} placeholder="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx" />
            </div>
            <button onClick={handleSavePush} disabled={saving !== null} className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50">
              {saving === 'push' ? '保存中...' : '保存推送配置'}
            </button>
          </div>
        )}
      </div>

      {/* 管道参数 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">实时管道参数</h2>
        {!loaded ? <p className="text-sm text-text-muted">加载中...</p> : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div><label className={labelClass}>新鲜内容时间窗(小时)</label><input type="number" className={inputClass} value={values['NEWS_FRESH_HOURS'] || ''} onChange={e => setValues({ ...values, NEWS_FRESH_HOURS: e.target.value })} /></div>
              <div><label className={labelClass}>单次采集上限</label><input type="number" className={inputClass} value={values['NEWS_FRESH_LIMIT'] || ''} onChange={e => setValues({ ...values, NEWS_FRESH_LIMIT: e.target.value })} /></div>
              <div><label className={labelClass}>AI 增强条数上限</label><input type="number" className={inputClass} value={values['NEWS_AI_ENRICH_LIMIT'] || ''} onChange={e => setValues({ ...values, NEWS_AI_ENRICH_LIMIT: e.target.value })} /></div>
              <div><label className={labelClass}>最低相关度</label><input type="number" className={inputClass} value={values['NEWS_FRESH_MIN_RELEVANCE'] || ''} onChange={e => setValues({ ...values, NEWS_FRESH_MIN_RELEVANCE: e.target.value })} /></div>
              <div><label className={labelClass}>最低质量分</label><input type="number" className={inputClass} value={values['NEWS_FRESH_MIN_QUALITY'] || ''} onChange={e => setValues({ ...values, NEWS_FRESH_MIN_QUALITY: e.target.value })} /></div>
              <div><label className={labelClass}>健康检查最小条目</label><input type="number" className={inputClass} value={values['NEWS_HEALTH_MIN_ITEMS'] || ''} onChange={e => setValues({ ...values, NEWS_HEALTH_MIN_ITEMS: e.target.value })} /></div>
              <div><label className={labelClass}>健康检查最小信源数</label><input type="number" className={inputClass} value={values['NEWS_HEALTH_MIN_SOURCES'] || ''} onChange={e => setValues({ ...values, NEWS_HEALTH_MIN_SOURCES: e.target.value })} /></div>
              <div><label className={labelClass}>强制要求微信源(1/0)</label><input className={inputClass} value={values['NEWS_HEALTH_REQUIRE_WECHAT'] || ''} onChange={e => setValues({ ...values, NEWS_HEALTH_REQUIRE_WECHAT: e.target.value })} /></div>
              <div><label className={labelClass}>信源过期天数</label><input type="number" className={inputClass} value={values['NEWS_SOURCE_STALE_DAYS'] || ''} onChange={e => setValues({ ...values, NEWS_SOURCE_STALE_DAYS: e.target.value })} /></div>
              <div><label className={labelClass}>信源失败阈值</label><input type="number" className={inputClass} value={values['NEWS_SOURCE_FAILURE_THRESHOLD'] || ''} onChange={e => setValues({ ...values, NEWS_SOURCE_FAILURE_THRESHOLD: e.target.value })} /></div>
              <div><label className={labelClass}>最低信源质量</label><input type="number" className={inputClass} value={values['NEWS_SOURCE_MIN_QUALITY'] || ''} onChange={e => setValues({ ...values, NEWS_SOURCE_MIN_QUALITY: e.target.value })} /></div>
            </div>
            <button onClick={handleSavePipeline} disabled={saving !== null} className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50">
              {saving === 'pipeline' ? '保存中...' : '保存管道参数'}
            </button>
          </div>
        )}
      </div>

      {/* 价格算法参数 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">价格算法参数</h2>
        {!loaded ? <p className="text-sm text-text-muted">加载中...</p> : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div><label className={labelClass}>价格算法版本</label><input className={inputClass} value={values['PRICE_ALGORITHM_VERSION'] || ''} onChange={e => setValues({ ...values, PRICE_ALGORITHM_VERSION: e.target.value })} /></div>
              <div><label className={labelClass}>日涨跌幅异常阈值(%)</label><input type="number" className={inputClass} value={values['PRICE_OUTLIER_DAY_CHANGE_THRESHOLD'] || ''} onChange={e => setValues({ ...values, PRICE_OUTLIER_DAY_CHANGE_THRESHOLD: e.target.value })} /></div>
              <div><label className={labelClass}>缺源回退天数</label><input type="number" className={inputClass} value={values['PRICE_MISSING_SOURCE_FALLBACK_DAYS'] || ''} onChange={e => setValues({ ...values, PRICE_MISSING_SOURCE_FALLBACK_DAYS: e.target.value })} /></div>
              <div><label className={labelClass}>预期回看天数</label><input type="number" className={inputClass} value={values['PRICE_EXPECTED_SOURCE_LOOKBACK_DAYS'] || ''} onChange={e => setValues({ ...values, PRICE_EXPECTED_SOURCE_LOOKBACK_DAYS: e.target.value })} /></div>
            </div>
            <button onClick={handleSavePrice} disabled={saving !== null} className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast disabled:opacity-50">
              {saving === 'price' ? '保存中...' : '保存价格算法参数'}
            </button>
          </div>
        )}
      </div>

      {/* 环境变量说明 */}
      <div className="bg-primary/5 rounded-lg border border-primary/20 p-5">
        <h2 className="font-heading font-semibold text-text mb-3">配置说明</h2>
        <p className="text-sm text-text-secondary">
          所有配置均保存在 <code className="text-xs bg-bg px-1.5 py-0.5 rounded">.env.local</code> 文件，不会影响已提交的 <code className="text-xs bg-bg px-1.5 py-0.5 rounded">.env</code>。
          修改后需重启后端服务生效。Pipeline 参数可在 <code className="text-xs bg-bg px-1.5 py-0.5 rounded">.env</code> 中设置默认值，管理员在后台的修改会覆盖。
        </p>
      </div>
    </div>
  );
}
