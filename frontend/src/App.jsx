import React from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { ThemeProvider } from './context/ThemeContext';
import { SessionProvider } from './context/SessionContext';
import { AppShell } from './components/layout/AppShell';
import Dashboard from './pages/Dashboard';
import Chat from './pages/Chat';
import Analytics from './pages/Analytics';
import DriveIntegration from './pages/DriveIntegration';
import DocumentExplorer from './pages/DocumentExplorer';
import RetrievalInspector from './pages/RetrievalInspector';

function PreserveQueryRedirect({ to }) {
  const location = useLocation();
  return <Navigate to={`${to}${location.search || ''}`} replace />;
}

function renderAdminChildren() {
  return (
    <>
      <Route index element={<Dashboard />} />
      <Route path="analytics" element={<Analytics />} />
      <Route path="drive" element={<DriveIntegration />} />
      <Route path="documents" element={<DocumentExplorer />} />
      <Route path="inspector" element={<RetrievalInspector />} />
      <Route path="*" element={<Navigate to="." replace />} />
    </>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <SessionProvider>
        <BrowserRouter>
          <Routes>
            {/* Standalone User Chat View — only Chat */}
            <Route path="/" element={<Navigate to="/chat" replace />} />
            <Route path="/chat" element={<Chat />} />

            {/* Admin Portal (/admin and /addmin alias) */}
            <Route path="/admin" element={<AppShell />}>
              {renderAdminChildren()}
            </Route>
            <Route path="/addmin" element={<AppShell />}>
              {renderAdminChildren()}
            </Route>

            {/* Legacy redirects preserving OAuth callback query params */}
            <Route path="/drive" element={<PreserveQueryRedirect to="/admin/drive" />} />
            <Route path="/analytics" element={<Navigate to="/admin/analytics" replace />} />
            <Route path="/documents" element={<Navigate to="/admin/documents" replace />} />
            <Route path="/inspector" element={<Navigate to="/admin/inspector" replace />} />
            <Route path="*" element={<Navigate to="/chat" replace />} />
          </Routes>
        </BrowserRouter>
      </SessionProvider>
    </ThemeProvider>
  );
}
