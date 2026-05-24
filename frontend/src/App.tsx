import { lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { Layout } from './components/layout';
import { useTheme } from './hooks';

// 路由懒加载
const DashboardPage = lazy(() => import('./pages/DashboardPage').then(m => ({ default: m.DashboardPage })));
const TrendPage = lazy(() => import('./pages/TrendPage').then(m => ({ default: m.TrendPage })));
const ComparePage = lazy(() => import('./pages/ComparePage').then(m => ({ default: m.ComparePage })));
const NewsPage = lazy(() => import('./pages/NewsPage').then(m => ({ default: m.NewsPage })));
const AdvicePage = lazy(() => import('./pages/AdvicePage').then(m => ({ default: m.AdvicePage })));
const KnowledgePage = lazy(() => import('./pages/KnowledgePage').then(m => ({ default: m.KnowledgePage })));
const SettingsPage = lazy(() => import('./pages/SettingsPage').then(m => ({ default: m.SettingsPage })));

// 加载骨架屏
function PageSkeleton() {
  return (
    <div className="space-y-6 p-6">
      <div className="h-8 w-48 bg-border rounded animate-pulse" />
      <div className="h-64 bg-border rounded animate-pulse" />
      <div className="h-32 bg-border rounded animate-pulse" />
    </div>
  );
}

function App() {
  // 初始化主题
  useTheme();

  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<Suspense fallback={<PageSkeleton />}><DashboardPage /></Suspense>} />
          <Route path="/trend" element={<Suspense fallback={<PageSkeleton />}><TrendPage /></Suspense>} />
          <Route path="/compare" element={<Suspense fallback={<PageSkeleton />}><ComparePage /></Suspense>} />
          <Route path="/news" element={<Suspense fallback={<PageSkeleton />}><NewsPage /></Suspense>} />
          <Route path="/advice" element={<Suspense fallback={<PageSkeleton />}><AdvicePage /></Suspense>} />
          <Route path="/knowledge" element={<Suspense fallback={<PageSkeleton />}><KnowledgePage /></Suspense>} />
          <Route path="/settings" element={<Suspense fallback={<PageSkeleton />}><SettingsPage /></Suspense>} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;