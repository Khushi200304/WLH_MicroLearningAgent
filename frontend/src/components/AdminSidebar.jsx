import { BarChart3, FolderUp, LogOut, Mail, PlayCircle, Send } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import { logout } from '../api';

const NAV = [
  { path: '/admin/dashboard', label: 'Dashboard', icon: BarChart3 },
  { path: '/admin/upload', label: 'Upload', icon: FolderUp },
  { path: '/admin/pipeline', label: 'Pipeline', icon: PlayCircle },
  { path: '/admin/emails', label: 'Emails', icon: Mail },
  { path: '/admin/send', label: 'Send Generic', icon: Send },
];

export default function AdminSidebar() {
  const navigate = useNavigate();
  const location = useLocation();
  const username = localStorage.getItem('wlh_user') || 'Admin';

  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <div className="brand-mark">
          <span className="brand-maq">MAQ</span>
          <span className="brand-product">WLH</span>
        </div>
        <p>Micro-Learning Admin</p>
      </div>

      {NAV.map(item => {
        const Icon = item.icon;
        return (
          <button
            key={item.path}
            className={`nav-item ${location.pathname.startsWith(item.path) ? 'active' : ''}`}
            onClick={() => navigate(item.path)}
          >
            <Icon aria-hidden="true" />
            {item.label}
          </button>
        );
      })}

      <div className="sidebar-bottom">
        <div className="sidebar-user">
          Signed in as <strong>{username}</strong>
        </div>
        <button className="nav-item" onClick={() => { logout(); navigate('/login'); }} style={{ color: 'var(--error)' }}>
          <LogOut aria-hidden="true" /> Sign Out
        </button>
      </div>
    </aside>
  );
}
