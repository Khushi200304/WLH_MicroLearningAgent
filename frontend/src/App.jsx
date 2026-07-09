import { BrowserRouter, Routes, Route, Navigate, Outlet } from 'react-router-dom';
import { isLoggedIn } from './api';
import AdminSidebar from './components/AdminSidebar';
import Login from './pages/Login';

import AdminDashboard from './pages/admin/AdminDashboard';
import TranscriptUpload from './pages/admin/TranscriptUpload';
import AdminPipeline from './pages/admin/AdminPipeline';
import AdminEmails from './pages/admin/AdminEmails';
import AdminEmailViewer from './pages/admin/AdminEmailViewer';
import AdminSendGeneric from './pages/admin/AdminSendGeneric';

function AdminLayout() {
  if (!isLoggedIn()) return <Navigate to="/login" replace />;
  return (
    <div className="app-shell">
      <AdminSidebar />
      <main className="main-content"><Outlet /></main>
    </div>
  );
}

function RootRedirect() {
  if (!isLoggedIn()) return <Navigate to="/login" replace />;
  return <Navigate to="/admin/dashboard" replace />;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />

        <Route element={<AdminLayout />}>
          <Route path="/admin/dashboard" element={<AdminDashboard />} />
          <Route path="/admin/upload" element={<TranscriptUpload />} />
          <Route path="/admin/pipeline" element={<AdminPipeline />} />
          <Route path="/admin/emails" element={<AdminEmails />} />
          <Route path="/admin/emails/:sessionId/:day" element={<AdminEmailViewer />} />
          <Route path="/admin/send" element={<AdminSendGeneric />} />
        </Route>

        <Route path="/" element={<RootRedirect />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
