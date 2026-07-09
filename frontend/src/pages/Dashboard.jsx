import { useEffect, useState } from 'react';
import { getSessions, getEmails, getPipelineStatus } from '../api';
import { formatSessionLabel } from '../utils/sessionLabel';

export default function Dashboard() {
  const [sessions, setSessions]         = useState([]);
  const [latestEmails, setLatestEmails] = useState([]);
  const [pipelineRunning, setPipeline]  = useState(false);
  const [loading, setLoading]           = useState(true);

  const username = localStorage.getItem('wlh_user') || 'Admin';

  useEffect(() => {
    Promise.all([getSessions(), getEmails(), getPipelineStatus()])
      .then(([s, e, p]) => {
        setSessions(s || []);
        setLatestEmails(e || []);
        setPipeline(p?.running || false);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  const latestSession = sessions[0] || null;

  return (
    <div className="fade-up">
      <div className="page-header">
        <div>
          <h2>Welcome back, {username} 👋</h2>
          <p className="page-subtitle">Weekly Learning Hour · Micro-Learning Dashboard</p>
        </div>
        <div className="flex gap-8 items-center">
          {pipelineRunning && (
            <span className="badge badge-yellow">⚡ Pipeline Running</span>
          )}
          <span className="badge badge-purple">
            {sessions.length} Session{sessions.length !== 1 ? 's' : ''}
          </span>
        </div>
      </div>

      <div className="page-body flex-col gap-16">
        {/* Stats row */}
        <div className="grid-3">
          <div className="card stat-card">
            <span className="card-title">Total Sessions</span>
            <span className="stat-value">{loading ? '—' : sessions.length}</span>
            <span className="text-sm text-muted">Pipeline runs</span>
          </div>
          <div className="card stat-card">
            <span className="card-title">Emails Generated</span>
            <span className="stat-value">{loading ? '—' : sessions.reduce((a, s) => a + s.email_count, 0)}</span>
            <span className="text-sm text-muted">Across all sessions</span>
          </div>
          <div className="card stat-card">
            <span className="card-title">Latest Session</span>
            <span className="stat-value" style={{ fontSize: 16, marginTop: 4 }}>
              {loading ? '—' : latestSession
                ? new Date(latestSession.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
                : 'No sessions yet'}
            </span>
            <span className="text-sm text-muted">{latestSession?.email_count || 0} emails</span>
          </div>
        </div>

        {/* Latest emails preview */}
        <div className="card">
          <div className="flex justify-between items-center" style={{ marginBottom: 16 }}>
            <span className="card-title">Latest Micro-Learning Plan</span>
            {latestSession && (
              <span className="badge badge-green">Session {formatSessionLabel(latestSession)}</span>
            )}
          </div>

          {loading ? (
            <p className="text-muted text-sm">Loading…</p>
          ) : latestEmails.length === 0 ? (
            <div className="empty-state">
              <div className="empty-icon">📭</div>
              <p>No emails generated yet.</p>
              <p className="text-sm">Run the pipeline to generate your first batch.</p>
            </div>
          ) : (
            <div className="grid-5">
              {latestEmails.map(email => (
                <div key={email.day} className="card" style={{ padding: 14 }}>
                  <div className="flex items-center gap-8" style={{ marginBottom: 8 }}>
                    <div className="email-day-badge" style={{ width: 28, height: 28, fontSize: 11 }}>
                      D{email.day}
                    </div>
                    <span className="badge badge-purple">Day {email.day}</span>
                  </div>
                  <p className="text-sm font-bold" style={{ marginBottom: 4, lineHeight: 1.3 }}>
                    {email.title}
                  </p>
                  <p className="text-xs text-muted" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {email.subject}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Recent sessions */}
        {sessions.length > 0 && (
          <div className="card">
            <span className="card-title" style={{ display: 'block', marginBottom: 12 }}>Session History</span>
            <div className="flex-col gap-8">
              {sessions.slice(0, 5).map((s, i) => (
                <div key={s.session_id} className="flex items-center justify-between" style={{ padding: '10px 0', borderBottom: i < Math.min(sessions.length, 5) - 1 ? '1px solid var(--border)' : 'none' }}>
                  <div>
                    <p className="text-sm font-bold" style={{ fontFamily: 'monospace' }}>
                      {formatSessionLabel(s)}
                    </p>
                    <p className="text-xs text-muted">
                      {new Date(s.created_at).toLocaleString('en-IN')}
                    </p>
                  </div>
                  <span className="badge badge-green">{s.email_count} emails</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
