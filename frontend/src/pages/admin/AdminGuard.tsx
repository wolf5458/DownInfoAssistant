// 管理后台密码验证守卫

import { useState } from 'react';
import { useNavigate } from 'react-router-dom';

// 检查是否已登录
export function useAdminAuth() {
  const token = localStorage.getItem('admin_token');
  const expiry = localStorage.getItem('admin_token_expiry');

  if (!token || !expiry) {
    return false;
  }

  // 检查是否过期（24小时）
  if (Date.now() > parseInt(expiry, 10)) {
    localStorage.removeItem('admin_token');
    localStorage.removeItem('admin_token_expiry');
    return false;
  }

  return true;
}

interface AdminGuardProps {
  children: React.ReactNode;
}

export function AdminGuard({ children }: AdminGuardProps) {
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  // 检查是否已登录
  const isAuthenticated = useAdminAuth();

  if (isAuthenticated) {
    return <>{children}</>;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      const res = await fetch('/api/admin/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password }),
      });

      const data = await res.json();

      if (res.ok && data.token) {
        // 保存 token，24小时过期
        localStorage.setItem('admin_token', data.token);
        localStorage.setItem('admin_token_expiry', String(Date.now() + 24 * 60 * 60 * 1000));
        // 刷新页面以重新渲染
        window.location.reload();
      } else {
        setError(data.detail || '密码错误');
      }
    } catch (e) {
      setError('连接失败，请检查网络');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-bg flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        <div className="bg-surface rounded-lg border border-border shadow-lg p-6">
          {/* 标题 */}
          <div className="text-center mb-6">
            <div className="inline-flex items-center justify-center w-12 h-12 rounded-full bg-primary/10 mb-3">
              <svg className="w-6 h-6 text-primary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
              </svg>
            </div>
            <h1 className="font-display text-xl font-bold text-text">管理后台</h1>
            <p className="text-sm text-text-muted mt-1">请输入管理员密码</p>
          </div>

          {/* 密码表单 */}
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="管理员密码"
                className="w-full px-4 py-3 rounded-md border border-border bg-surface text-text placeholder:text-text-muted focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
                autoFocus
              />
            </div>

            {error && (
              <div className="text-sm text-down bg-down/10 rounded-md p-3">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading || !password}
              className="w-full px-4 py-3 bg-primary text-white rounded-md font-medium hover:bg-primary-dark transition-fast disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {loading ? '验证中...' : '进入管理后台'}
            </button>
          </form>

          {/* 返回首页 */}
          <div className="mt-6 text-center">
            <button
              onClick={() => navigate('/')}
              className="text-sm text-text-muted hover:text-primary transition-fast"
            >
              ← 返回首页
            </button>
          </div>
        </div>

        {/* 提示 */}
        <div className="mt-4 text-center text-xs text-text-muted">
          管理后台仅供管理员使用
        </div>
      </div>
    </div>
  );
}
