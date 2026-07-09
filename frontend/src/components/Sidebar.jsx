import { useNavigate, useLocation } from 'react-router-dom';
import { logout } from '../api';

const NAV = [
  { path: '/dashboard', label: 'Dashboard',    icon: '🏠' },
  { path: '/emails',    label: 'View Emails',  icon: '📧' },
  { path: '/send',      label: 'Send Emails',  icon: '📤' },
  { path: '/pipeline',  label: 'Pipeline',     icon: '⚡' },
];

export default function Sidebar() {
  const navigate  = useNavigate();
  const location  = useLocation();
  const username  = localStorage.getItem('wlh_user') || 'Admin';

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <h1>🎓 WLH Agent</h1>
        <p>Micro-Learning System</p>
      </div>

      {NAV.map(item => (
        <button
          key={item.path}
          id={`nav-${item.label.toLowerCase().replace(/\s+/g, '-')}`}
          className={`nav-item ${location.pathname.startsWith(item.path) ? 'active' : ''}`}
          onClick={() => navigate(item.path)}
        >
          <span>{item.icon}</span>
          {item.label}
        </button>
      ))}

      <div className="sidebar-bottom">
        <div style={{ padding: '0 12px 12px', fontSize: 12, color: 'var(--text-dim)' }}>
          Signed in as <strong style={{ color: 'var(--text-muted)' }}>{username}</strong>
        </div>
        <button
          id="logout-btn"
          className="nav-item"
          onClick={handleLogout}
          style={{ color: 'var(--error)' }}
        >
          <span>🚪</span> Sign Out
        </button>
      </div>
    </aside>
  );
}
