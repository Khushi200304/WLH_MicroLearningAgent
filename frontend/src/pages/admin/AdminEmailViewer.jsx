import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { getEmail, getEmails } from '../../api';

export default function AdminEmailViewer() {
  const { sessionId, day } = useParams();
  const navigate = useNavigate();
  const [email, setEmail] = useState(null);
  const [allEmails, setAllEmails] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      getEmail(sessionId, parseInt(day)),
      getEmails(sessionId),
    ])
      .then(([emailData, emails]) => {
        setEmail(emailData);
        setAllEmails(emails || []);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [sessionId, day]);

  const currentDay = parseInt(day);
  const maxDay = allEmails.length
    ? Math.max(...allEmails.map(e => e.day))
    : currentDay;
  const prevEmail = allEmails.find(e => e.day === currentDay - 1);
  const nextEmail = allEmails.find(e => e.day === currentDay + 1);
  const dayLabel = email?.track_topic
    ? `${email.track_topic} — Day ${email.topic_day || email.day}`
    : `Day ${email?.day}`;

  const goBackToList = () => {
    navigate('/admin/emails', { state: { sessionId } });
  };

  if (loading) {
    return <div className="page-body"><p className="text-muted">Loading email…</p></div>;
  }

  if (!email) {
    return (
      <div className="page-body">
        <div className="empty-state">
          <p>Email not found.</p>
          <button className="btn btn-ghost" onClick={goBackToList}>← Back</button>
        </div>
      </div>
    );
  }

  return (
    <div className="fade-up">
      <div className="page-header">
        <div>
          <h2>{dayLabel} Email</h2>
          <p className="page-subtitle">
            Session: <span style={{ fontFamily: 'monospace', fontSize: 12 }}>{sessionId.slice(0, 16)}…</span>
          </p>
        </div>
        <button className="btn btn-ghost" onClick={goBackToList}>← Back to list</button>
      </div>

      <div className="page-body flex-col gap-16">
        <div className="email-viewer">
          <div className="email-viewer-header">
            <div className="email-viewer-subject">{email.subject}</div>
            <div className="email-viewer-meta">
              <span>{dayLabel}</span>
              <span>{email.title}</span>
              <span>{new Date(email.created_at).toLocaleString('en-IN')}</span>
            </div>
          </div>
          <pre className="email-body">{email.email_content}</pre>
        </div>

        <div className="flex justify-between">
          {prevEmail && (
            <button className="btn btn-ghost" onClick={() => navigate(`/admin/emails/${sessionId}/${prevEmail.day}`)}>
              ← {prevEmail.track_topic ? `${prevEmail.track_topic} Day ${prevEmail.topic_day || prevEmail.day}` : `Day ${prevEmail.day}`}
            </button>
          )}
          <span />
          {nextEmail && (
            <button className="btn btn-ghost" onClick={() => navigate(`/admin/emails/${sessionId}/${nextEmail.day}`)}>
              {nextEmail.track_topic ? `${nextEmail.track_topic} Day ${nextEmail.topic_day || nextEmail.day}` : `Day ${nextEmail.day}`} →
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
