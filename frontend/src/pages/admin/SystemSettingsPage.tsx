// 系统设置页面

import { useEffect, useState } from 'react';

export function SystemSettingsPage() {
  const [savedMessage, setSavedMessage] = useState<string | null>(null);

  // AI 配置
  const [aiConfig, setAiConfig] = useState({
    provider: 'stepfun',
    apiKey: '',
    model: 'step-3.5-flash',
  });

  // 推送配置
  const [pushConfig, setPushConfig] = useState({
    emailEnabled: false,
    smtpHost: 'smtp.qq.com',
    smtpPort: '465',
    smtpUser: '',
    smtpPass: '',
    alertEmailTo: '',
    wechatEnabled: false,
    wechatWebhook: '',
    alertThreshold: '3.0',
  });

  useEffect(() => {
    try {
      const savedAi = localStorage.getItem('admin_ai_config_draft');
      const savedPush = localStorage.getItem('admin_push_config_draft');
      if (savedAi) setAiConfig(JSON.parse(savedAi));
      if (savedPush) setPushConfig(JSON.parse(savedPush));
    } catch {
      localStorage.removeItem('admin_ai_config_draft');
      localStorage.removeItem('admin_push_config_draft');
    }
  }, []);

  const handleSaveAiConfig = () => {
    localStorage.setItem('admin_ai_config_draft', JSON.stringify(aiConfig));
    setSavedMessage('AI 配置已保存为本浏览器草稿；生产环境请同步修改 .env 并重启后端。');
    setTimeout(() => setSavedMessage(null), 5000);
  };

  const handleSavePushConfig = () => {
    localStorage.setItem('admin_push_config_draft', JSON.stringify(pushConfig));
    setSavedMessage('推送配置已保存为本浏览器草稿；生产环境请同步修改 .env 并重启后端。');
    setTimeout(() => setSavedMessage(null), 5000);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-text">系统设置</h1>
        <p className="text-sm text-text-muted mt-1">配置 AI 服务、推送渠道和系统参数</p>
      </div>

      {savedMessage && (
        <div className="bg-up/10 border border-up/20 rounded-lg p-4 text-sm text-up">
          {savedMessage}
        </div>
      )}

      {/* AI 配置 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">AI 服务配置</h2>

        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-text mb-1">AI 提供商</label>
            <select
              value={aiConfig.provider}
              onChange={(e) => setAiConfig({ ...aiConfig, provider: e.target.value })}
              className="w-full px-4 py-2 rounded-md border border-border bg-surface text-text"
            >
              <option value="stepfun">阶跃星辰 (StepFun)</option>
              <option value="openai">OpenAI</option>
              <option value="deepseek">DeepSeek</option>
              <option value="zhipu">智谱 AI</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-text mb-1">API Key</label>
            <input
              type="password"
              value={aiConfig.apiKey}
              onChange={(e) => setAiConfig({ ...aiConfig, apiKey: e.target.value })}
              placeholder="sk-..."
              className="w-full px-4 py-2 rounded-md border border-border bg-surface text-text placeholder:text-text-muted"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-text mb-1">模型</label>
            <input
              type="text"
              value={aiConfig.model}
              onChange={(e) => setAiConfig({ ...aiConfig, model: e.target.value })}
              className="w-full px-4 py-2 rounded-md border border-border bg-surface text-text"
            />
          </div>

          <button
            onClick={handleSaveAiConfig}
            className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast"
          >
            保存 AI 配置草稿
          </button>
        </div>
      </div>

      {/* 推送配置 */}
      <div className="bg-surface rounded-lg border border-border p-5">
        <h2 className="font-heading font-semibold text-text mb-4">价格预警推送</h2>

        <div className="space-y-4">
          {/* 预警阈值 */}
          <div>
            <label className="block text-sm font-medium text-text mb-1">预警阈值 (%)</label>
            <input
              type="number"
              step="0.1"
              value={pushConfig.alertThreshold}
              onChange={(e) => setPushConfig({ ...pushConfig, alertThreshold: e.target.value })}
              className="w-full px-4 py-2 rounded-md border border-border bg-surface text-text"
            />
            <p className="text-xs text-text-muted mt-1">价格涨跌幅超过此阈值时触发预警</p>
          </div>

          {/* 邮件推送 */}
          <div className="border-t border-border pt-4">
            <label className="flex items-center justify-between mb-3 cursor-pointer rounded-md px-2 py-1 hover:bg-primary/5 transition-fast">
              <span className="text-sm font-medium text-text">邮件推送</span>
              <span className="relative inline-flex items-center">
                <input
                  type="checkbox"
                  checked={pushConfig.emailEnabled}
                  onChange={(e) => setPushConfig({ ...pushConfig, emailEnabled: e.target.checked })}
                  className="sr-only peer"
                />
                <div className="w-11 h-6 bg-border rounded-full peer peer-checked:bg-primary transition-fast after:content-[''] after:absolute after:top-0.5 after:left-0.5 after:bg-white after:rounded-full after:h-5 after:w-5 after:transition-fast peer-checked:after:translate-x-5" />
              </span>
            </label>

            {pushConfig.emailEnabled && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pl-4">
                <div>
                  <label className="block text-xs text-text-muted mb-1">SMTP 服务器</label>
                  <input
                    type="text"
                    value={pushConfig.smtpHost}
                    onChange={(e) => setPushConfig({ ...pushConfig, smtpHost: e.target.value })}
                    className="w-full px-3 py-2 rounded-md border border-border bg-surface text-text text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs text-text-muted mb-1">端口</label>
                  <input
                    type="text"
                    value={pushConfig.smtpPort}
                    onChange={(e) => setPushConfig({ ...pushConfig, smtpPort: e.target.value })}
                    className="w-full px-3 py-2 rounded-md border border-border bg-surface text-text text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs text-text-muted mb-1">发件邮箱</label>
                  <input
                    type="text"
                    value={pushConfig.smtpUser}
                    onChange={(e) => setPushConfig({ ...pushConfig, smtpUser: e.target.value })}
                    className="w-full px-3 py-2 rounded-md border border-border bg-surface text-text text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs text-text-muted mb-1">授权码/密码</label>
                  <input
                    type="password"
                    value={pushConfig.smtpPass}
                    onChange={(e) => setPushConfig({ ...pushConfig, smtpPass: e.target.value })}
                    className="w-full px-3 py-2 rounded-md border border-border bg-surface text-text text-sm"
                  />
                </div>
                <div className="md:col-span-2">
                  <label className="block text-xs text-text-muted mb-1">收件邮箱</label>
                  <input
                    type="text"
                    value={pushConfig.alertEmailTo}
                    onChange={(e) => setPushConfig({ ...pushConfig, alertEmailTo: e.target.value })}
                    className="w-full px-3 py-2 rounded-md border border-border bg-surface text-text text-sm"
                  />
                </div>
              </div>
            )}
          </div>

          {/* 企业微信 */}
          <div className="border-t border-border pt-4">
            <label className="flex items-center justify-between mb-3 cursor-pointer rounded-md px-2 py-1 hover:bg-primary/5 transition-fast">
              <span className="text-sm font-medium text-text">企业微信推送</span>
              <span className="relative inline-flex items-center">
                <input
                  type="checkbox"
                  checked={pushConfig.wechatEnabled}
                  onChange={(e) => setPushConfig({ ...pushConfig, wechatEnabled: e.target.checked })}
                  className="sr-only peer"
                />
                <div className="w-11 h-6 bg-border rounded-full peer peer-checked:bg-primary transition-fast after:content-[''] after:absolute after:top-0.5 after:left-0.5 after:bg-white after:rounded-full after:h-5 after:w-5 after:transition-fast peer-checked:after:translate-x-5" />
              </span>
            </label>

            {pushConfig.wechatEnabled && (
              <div className="pl-4">
                <label className="block text-xs text-text-muted mb-1">Webhook URL</label>
                <input
                  type="text"
                  value={pushConfig.wechatWebhook}
                  onChange={(e) => setPushConfig({ ...pushConfig, wechatWebhook: e.target.value })}
                  placeholder="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx"
                  className="w-full px-3 py-2 rounded-md border border-border bg-surface text-text text-sm"
                />
              </div>
            )}
          </div>

          <button
            onClick={handleSavePushConfig}
            className="px-4 py-2 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast"
          >
            保存推送配置草稿
          </button>
        </div>
      </div>

      {/* 环境变量说明 */}
      <div className="bg-primary/5 rounded-lg border border-primary/20 p-5">
        <h2 className="font-heading font-semibold text-text mb-3">环境变量配置</h2>
        <p className="text-sm text-text-secondary mb-3">
          当前页面不会直接写入服务器 .env，避免浏览器误改生产密钥。确认配置后请在部署机器编辑 .env：
        </p>
        <pre className="text-xs text-text-muted bg-bg rounded p-3 overflow-x-auto">
{`# AI 配置
AI_PROVIDER=stepfun
AI_API_KEY=sk-xxx
AI_MODEL=step-3.5-flash

# 邮件推送
SMTP_HOST=smtp.qq.com
SMTP_PORT=465
SMTP_USER=xxx@qq.com
SMTP_PASS=xxxx
ALERT_EMAIL_TO=xxx@company.com

# 企业微信
WECHAT_WEBHOOK_URL=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx

# 预警阈值
PRICE_ALERT_THRESHOLD=3.0`}
        </pre>
      </div>
    </div>
  );
}
