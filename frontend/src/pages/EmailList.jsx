import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { getSessions, getEmails } from '../api';
import { formatSessionLabel } from '../utils/sessionLabel';

export default function EmailList() {
  const [sessions, setSessions]   = useState([]);
  const [selectedId, setSelected] = useState('');
  const [emails, setEmails]       = useState([]);
  const [loading, setLoading]     = useState(true);
  const navigate = useNavigate();

  useEffect(() => {
    getSessions()
      .then(s => {
        setSessions(s || []);
        if (s?.length) setSelected(s[0].session_id);
      })
      .catch(console.error);
  }, []);

  useEffect(() => {
    if (!selectedId) { setLoading(false); return; }
    setLoading(true);
    getEmails(selectedId)
      .then(e => setEmails(e || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [selectedId]);

  return (
    <div className="fade-up">
      <div className="page-header">
        <div>
          <h2>📧 Generated Emails</h2>
          <p className="page-subtitle">Browse and preview all micro-learning email drafts</p>
        </div>
      </div>

      <div className="page-body flex-col gap-16">
        {/* Session selector */}
        <div className="card">
          <div className="flex items-center gap-12">
            <label className="form-label" style={{ flexShrink: 0 }}>Session:</label>
            <select
              id="session-select"
              className="select-input"
              value={selectedId}
              onChange={e => setSelected(e.target.value)}
            >
              {sessions.length === 0 && <option value="">No sessions available</option>}
              {sessions.map(s => (
                <option key={s.session_id} value={s.session_id}>
                  {formatSessionLabel(s)} — {new Date(s.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })} ({s.email_count} emails)
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Email rows */}
        {loading ? (
          <p className="text-muted text-sm">Loading emails…</p>
        ) : emails.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">📭</div>
            <p>No emails found for this session.</p>
          </div>
        ) : (
          <div className="email-list">
            {emails.map(email => (
              <div
                key={email.id}
                id={`email-row-day-${email.day}`}
                className="email-row"
                onClick={() => navigate(`/emails/${email.session_id}/${email.day}`)}
              >
                <div className="email-day-badge">D{email.day}</div>
                <div className="email-meta">
                  <div className="email-title">{email.title}</div>
                  <div className="email-subject">{email.subject}</div>
                </div>
                <div className="email-actions">
                  <span className="badge badge-purple">Day {email.day}</span>
                  <button
                    id={`view-email-${email.day}`}
                    className="btn btn-ghost btn-sm"
                    onClick={e => { e.stopPropagation(); navigate(`/emails/${email.session_id}/${email.day}`); }}
                  >
                    View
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
