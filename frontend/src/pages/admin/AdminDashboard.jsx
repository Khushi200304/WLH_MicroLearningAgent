import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { getAdminSessions, getAdminPipelineStatus } from '../../api';
import { formatSessionLabel } from '../../utils/sessionLabel';

const STATUS_BADGE = {
  generated: 'badge-purple',
  completed: 'badge-green',
};

export default function AdminDashboard() {
  const [sessions, setSessions] = useState([]);
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  useEffect(() => {
    Promise.all([getAdminSessions(), getAdminPipelineStatus()])
      .then(([s, p]) => {
        setSessions(s || []);
        setRunning(p?.running || false);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="fade-up">
      <div className="page-header">
        <div>
          <h2>Admin Dashboard</h2>
          <p className="page-subtitle">Upload transcripts, generate emails, and send to recipients</p>
        </div>
        {running && <span className="badge badge-yellow">Pipeline Running</span>}
      </div>

      <div className="page-body flex-col gap-16">
        <div className="grid-2">
          <div className="card stat-card">
            <span className="card-title">Total Sessions</span>
            <span className="stat-value">{loading ? '—' : sessions.length}</span>
          </div>
          <div className="card stat-card">
            <span className="card-title">Generated</span>
            <span className="stat-value">{loading ? '—' : sessions.filter(s => s.status === 'generated').length}</span>
          </div>
        </div>

        <div className="card">
          <div className="flex justify-between items-center" style={{ marginBottom: 16 }}>
            <span className="card-title">Sessions</span>
            <button className="btn btn-primary btn-sm" onClick={() => navigate('/admin/upload')}>
              + New Upload
            </button>
          </div>

          {loading ? (
            <p className="text-muted text-sm">Loading…</p>
          ) : sessions.length === 0 ? (
            <div className="empty-state">
              <div className="empty-icon">📭</div>
              <p>No sessions yet. Upload transcripts to get started.</p>
            </div>
          ) : (
            <div className="flex-col gap-12">
              {sessions.map(s => (
                <div key={s.session_id} className="email-row" onClick={() => navigate('/admin/emails', { state: { sessionId: s.session_id } })} >
                  <div className="email-meta">
                    <div className="email-title" style={{ fontSize: 15 }}>
                      {formatSessionLabel(s)}
                    </div>
                    <div className="email-subject">
                      {new Date(s.created_at).toLocaleString('en-IN')} · {s.email_count} emails
                    </div>
                  </div>
                  <div className="email-actions">
                    <span className={`badge ${STATUS_BADGE[s.status] || 'badge-purple'}`}>{s.status}</span>
                    {s.email_count > 0 && (
                      <button className="btn btn-ghost btn-sm" onClick={e => { e.stopPropagation(); navigate('/admin/send'); }}>
                        Send Emails
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
