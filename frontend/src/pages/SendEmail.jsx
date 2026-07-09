import { useEffect, useState } from 'react';
import { getSessions, sendEmails } from '../api';
import { formatSessionLabel } from '../utils/sessionLabel';

export default function SendEmail() {
  const [sessions, setSessions]   = useState([]);
  const [selectedId, setSelected] = useState('');
  const [dayMode, setDayMode]     = useState('all');  // 'all' | '1'…'5'
  const [loading, setLoading]     = useState(false);
  const [result, setResult]       = useState(null);

  useEffect(() => {
    getSessions()
      .then(s => {
        setSessions(s || []);
        if (s?.length) setSelected(s[0].session_id);
      })
      .catch(console.error);
  }, []);

  const handleSend = async () => {
    if (!selectedId) return;
    setLoading(true);
    setResult(null);
    const dayArg = dayMode === 'all' ? null : parseInt(dayMode);
    try {
      const r = await sendEmails(selectedId, dayArg);
      setResult({ success: true, data: r });
    } catch (err) {
      setResult({ success: false, error: err.message });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fade-up">
      <div className="page-header">
        <div>
          <h2>📤 Send Emails</h2>
          <p className="page-subtitle">Dispatch micro-learning emails via SMTP</p>
        </div>
      </div>

      <div className="page-body flex-col gap-16">
        {result && (
          <div className={`alert ${result.success ? 'alert-success' : 'alert-error'}`}>
            {result.success ? (
              <div>
                <strong>✅ Email(s) sent successfully!</strong>
                <p>Recipients: {result.data?.recipients?.join(', ')}</p>
                {result.data?.sent?.map(s => (
                  <p key={s.day}>• Day {s.day}: {s.title}</p>
                ))}
                {result.data?.errors?.length > 0 && (
                  <p style={{ color: 'var(--error)', marginTop: 4 }}>
                    ⚠ Errors: {result.data.errors.map(e => `Day ${e.day}: ${e.error}`).join('; ')}
                  </p>
                )}
              </div>
            ) : (
              <span>❌ Failed: {result.error}</span>
            )}
          </div>
        )}

        <div className="card">
          <h3 style={{ marginBottom: 20, fontSize: 15, fontWeight: 600 }}>Send Configuration</h3>

          <div className="flex-col gap-16">
            <div className="form-group">
              <label className="form-label">Session</label>
              <select
                id="send-session-select"
                className="select-input"
                value={selectedId}
                onChange={e => setSelected(e.target.value)}
              >
                {sessions.length === 0 && <option value="">No sessions available</option>}
                {sessions.map(s => (
                  <option key={s.session_id} value={s.session_id}>
                    {formatSessionLabel(s)} — {new Date(s.created_at).toLocaleDateString('en-IN')} ({s.email_count} emails)
                  </option>
                ))}
              </select>
            </div>

            <div className="form-group">
              <label className="form-label">Which Day(s)?</label>
              <div className="flex gap-8" style={{ flexWrap: 'wrap' }}>
                {['all', '1', '2', '3', '4'].map(d => (
                  <button
                    key={d}
                    id={`day-btn-${d}`}
                    className={`btn ${dayMode === d ? 'btn-primary' : 'btn-ghost'}`}
                    onClick={() => setDayMode(d)}
                  >
                    {d === 'all' ? '📋 All Days' : `Day ${d}`}
                  </button>
                ))}
              </div>
            </div>

            <div className="alert alert-info">
              Emails are sent through the SMTP server configured in the backend <code>.env</code> file
              (<code>SMTP_HOST</code>, <code>SMTP_USERNAME</code>, etc.).
            </div>

            <button
              id="send-btn"
              className="btn btn-success btn-lg"
              onClick={handleSend}
              disabled={loading || !selectedId}
              style={{ alignSelf: 'flex-start' }}
            >
              {loading ? 'Sending…' : `📤 Send ${dayMode === 'all' ? 'All 4 Emails' : `Day ${dayMode} Email`}`}
            </button>
          </div>
        </div>

        {/* SMTP setup guide */}
        <div className="card">
          <span className="card-title" style={{ display: 'block', marginBottom: 12 }}>
            Setup Checklist
          </span>
          <div className="flex-col gap-8">
            {[
              { icon: '✅', text: 'SMTP settings are configured in backend .env (SMTP_HOST, SMTP_USERNAME, SMTP_PASSWORD, SMTP_FROM_EMAIL)' },
              { icon: '✅', text: 'recipients.json exists at the project root' },
              { icon: '✅', text: 'At least one session has been generated' },
            ].map((item, i) => (
              <div key={i} className="flex gap-8 items-center text-sm">
                <span>{item.icon}</span>
                <span className="text-muted">{item.text}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
