import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { getAdminSessions, getEmails } from '../../api';
import { formatSessionLabel } from '../../utils/sessionLabel';

export default function AdminEmails() {
  const location = useLocation();
  const navigate = useNavigate();
  const [sessions, setSessions] = useState([]);
  const [selectedId, setSelectedId] = useState(location.state?.sessionId || '');
  const [emails, setEmails] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (location.state?.sessionId) {
      setSelectedId(location.state.sessionId);
    }
  }, [location.state?.sessionId]);

  useEffect(() => {
    getAdminSessions().then(s => {
      setSessions(s || []);
      if (!location.state?.sessionId && !selectedId && s?.length) {
        setSelectedId(s[0].session_id);
      }
    }).catch(console.error);
  }, []);

  useEffect(() => {
    if (!selectedId) { setLoading(false); return; }
    setLoading(true);
    getEmails(selectedId).then(e => setEmails(e || [])).catch(console.error).finally(() => setLoading(false));
  }, [selectedId]);

  return (
    <div className="fade-up">
      <div className="page-header">
        <div>
          <h2>Generated Emails</h2>
          <p className="page-subtitle">Preview generated micro-learning emails</p>
        </div>
        {emails.length > 0 && (
          <button className="btn btn-primary" onClick={() => navigate('/admin/send')}>
            Send Emails
          </button>
        )}
      </div>

      <div className="page-body flex-col gap-16">
        <div className="card">
          <select className="select-input" value={selectedId} onChange={e => setSelectedId(e.target.value)}>
            {sessions.map(s => (
              <option key={s.session_id} value={s.session_id}>
                {formatSessionLabel(s)} — {s.status} ({s.email_count} emails)
              </option>
            ))}
          </select>
        </div>

        {loading ? (
          <p className="text-muted">Loading…</p>
        ) : emails.length === 0 ? (
          <div className="empty-state">
            <p>No emails yet. Run the pipeline first.</p>
            <button className="btn btn-ghost" onClick={() => navigate('/admin/pipeline')}>Go to Pipeline</button>
          </div>
        ) : (
          <div className="email-list">
            {emails.map(email => (
              <div
                key={email.id}
                className="email-row"
                onClick={() => navigate(`/admin/emails/${selectedId}/${email.day}`)}
              >
                <div className="email-day-badge">
                  {email.track_topic ? `T${email.track_index || '?'}` : `D${email.day}`}
                </div>
                <div className="email-meta">
                  <div className="email-title">{email.title}</div>
                  <div className="email-subject">{email.subject}</div>
                  {email.track_topic && (
                    <div className="text-muted" style={{ fontSize: 12, marginTop: 4 }}>
                      {email.track_topic} — Day {email.topic_day || email.day}
                    </div>
                  )}
                </div>
                <div className="email-actions">
                  <span className="badge badge-purple">
                    {email.track_topic
                      ? `Day ${email.topic_day || email.day}`
                      : `Day ${email.day}`}
                  </span>
                  <button
                    className="btn btn-ghost btn-sm"
                    onClick={e => { e.stopPropagation(); navigate(`/admin/emails/${selectedId}/${email.day}`); }}
                  >
                    View Full Email
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
