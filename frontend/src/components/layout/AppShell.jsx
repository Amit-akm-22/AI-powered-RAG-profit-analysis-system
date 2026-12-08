import React, { useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { systemApi } from '../../services/api';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';

function resolveAdminTitle(pathname) {
  if (pathname.endsWith('/analytics')) return 'Analytics';
  if (pathname.endsWith('/drive')) return 'Google Drive';
  if (pathname.endsWith('/documents')) return 'Profit Records';
  if (pathname.endsWith('/inspector')) return 'Search Inspector';
  return 'Dashboard';
}

export function AppShell({ children = null }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [systemStatus, setSystemStatus] = useState(null);
  const location = useLocation();

  useEffect(() => {
    let active = true;
    systemApi
      .getStatus()
      .then((res) => {
        if (active) setSystemStatus(res);
      })
      .catch(() => {
        // Ignore when offline
      });
    return () => {
      active = false;
    };
  }, [location.pathname]);

  const title = resolveAdminTitle(location.pathname);

  return (
    <div className="flex min-h-screen bg-[#eef2f6] text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          title={title}
          systemStatus={systemStatus}
          onOpenSidebar={() => setSidebarOpen(true)}
        />
        <main className="mx-auto w-full max-w-7xl flex-1 p-5 sm:p-8">
          {children || <Outlet />}
        </main>
      </div>
    </div>
  );
}
