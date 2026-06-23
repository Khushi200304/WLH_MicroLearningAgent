import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { getEmail, sendEmails } from '../api';

export default function EmailViewer() {
  const { sessionId, day } = useParams();
  const navigate = useNavigate();
  const [email, setEmail]       = useState(null);
  const [loading, setLoading]   = useState(true);
  const [sending, setSending]   = useState(false);
  const [result, setResult]     = useState(null);

  useEffect(() => {
    getEmail(sessionId, parseInt(day))
      .then(e => setEmail(e))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [sessionId, day]);

  const handleSend = async () => {
    setSending(true);
    setResult(null);
    try {
      const r = await sendEmails(sessionId, parseInt(day));
      setResult({ success: true, data: r });
    } catch (err) {
      setResult({ success: false, error: err.message });
    } finally {
      setSending(false);
    }
  };

  if (loading) return (
    <div className="page-body">
      <p className="text-muted">Loading email…</p>
    </div>
  );

  if (!email) return (
    <div className="page-body">
      <div className="empty-state">
        <div className="empty-icon">❌</div>
        <p>Email not found.</p>
        <button className="btn btn-ghost" onClick={() => navigate('/emails')}>← Back to list</button>
      </div>
    </div>
  );

  return (
    <div className="fade-up">
      <div className="page-header">
        <div>
          <h2>Day {email.day} Email</h2>
          <p className="page-subtitle">
            Session: <span style={{ fontFamily: 'monospace', fontSize: 12 }}>{sessionId.slice(0, 16)}…</span>
          </p>
        </div>
        <div className="flex gap-8">
          <button className="btn btn-ghost" onClick={() => navigate('/emails')}>
            ← Back
          </button>
          <button
            id={`send-email-day-${day}`}
            className="btn btn-success"
            onClick={handleSend}
            disabled={sending}
          >
            {sending ? 'Sending…' : '📤 Send via SMTP'}
          </button>
        </div>
      </div>

      <div className="page-body flex-col gap-16">
        {result && (
          <div className={`alert ${result.success ? 'alert-success' : 'alert-error'}`}>
            {result.success
              ? `✅ Email sent successfully to ${result.data?.recipients?.join(', ') || 'recipients'}`
              : `❌ Failed: ${result.error}`
            }
          </div>
        )}

        <div className="email-viewer">
          <div className="email-viewer-header">
            <div className="email-viewer-subject">{email.subject}</div>
            <div className="email-viewer-meta">
              <span>📅 Day {email.day}</span>
              <span>🏷 {email.title}</span>
              <span>🕐 {new Date(email.created_at).toLocaleString('en-IN')}</span>
            </div>
          </div>
          <pre className="email-body">{email.email_content}</pre>
        </div>

        {/* Navigation between days */}
        <div className="flex justify-between">
          {parseInt(day) > 1 && (
            <button
              className="btn btn-ghost"
              onClick={() => navigate(`/emails/${sessionId}/${parseInt(day) - 1}`)}
            >
              ← Day {parseInt(day) - 1}
            </button>
          )}
          <span />
          {parseInt(day) < 5 && (
            <button
              className="btn btn-ghost"
              onClick={() => navigate(`/emails/${sessionId}/${parseInt(day) + 1}`)}
            >
              Day {parseInt(day) + 1} →
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
