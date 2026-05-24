// 管理后台布局

import { Outlet } from 'react-router-dom';
import { AdminSidebar } from '../../components/admin/AdminSidebar';

export function AdminLayout() {
  return (
    <div className="flex min-h-screen bg-bg">
      <AdminSidebar />
      <main className="flex-1 overflow-x-hidden">
        <div className="p-6">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
