import { useEffect, useState } from 'react';
import { getAdminSessions, getEmails, sendGenericEmails, scheduleEmails, getScheduledEmails, deleteScheduledEmail } from '../../api';
import { formatSessionLabel } from '../../utils/sessionLabel';


export default function AdminSendGeneric() {
  const [sessions, setSessions] = useState([]);
  const [selectedId, setSelectedId] = useState('');
  const [sessionEmails, setSessionEmails] = useState([]);
  const [dayMode, setDayMode] = useState('all');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [activeTab, setActiveTab] = useState('send');

  // Schedule state
  const [scheduleTime, setScheduleTime] = useState('09:00');
  const [scheduleLoading, setScheduleLoading] = useState(false);
  const [scheduleResult, setScheduleResult] = useState(null);
  const [schedules, setSchedules] = useState([]);
  const [schedulesLoading, setSchedulesLoading] = useState(false);

  useEffect(() => {
    getAdminSessions()
      .then(s => {
        const reviewable = (s || []).filter(x => x.email_count > 0);
        setSessions(reviewable);
        if (reviewable.length) setSelectedId(reviewable[0].session_id);
      })
      .catch(console.error);
  }, []);

  useEffect(() => {
    if (activeTab === 'schedule') loadSchedules();
  }, [activeTab]);

  useEffect(() => {
    if (!selectedId) {
      setSessionEmails([]);
      return;
    }
    getEmails(selectedId)
      .then(emails => setSessionEmails(emails || []))
      .catch(() => setSessionEmails([]));
  }, [selectedId]);

  const topicDayOf = (email) => email.topic_day ?? email.day;

  const dayOptions = sessionEmails.length
    ? [...new Set(sessionEmails.map(topicDayOf))].sort((a, b) => a - b)
    : [];

  const countForTopicDay = (d) =>
    sessionEmails.filter((e) => topicDayOf(e) === d).length;

  const loadSchedules = () => {
    setSchedulesLoading(true);
    getScheduledEmails()
      .then(s => setSchedules(s || []))
      .catch(console.error)
      .finally(() => setSchedulesLoading(false));
  };

  const handleSend = async () => {
    if (!selectedId) return;
    setLoading(true);
    setResult(null);
    const dayArg = dayMode === 'all' ? null : parseInt(dayMode);
    try {
      const r = await sendGenericEmails(selectedId, dayArg);
      if (!r) {
        setResult({ success: false, error: 'Session expired or request failed. Please log in again.' });
        return;
      }
      setResult({ success: (r.sent_count || 0) > 0, data: r });
    } catch (err) {
      setResult({ success: false, error: err.message });
    } finally {
      setLoading(false);
    }
  };


  const handleSchedule = async () => {
    if (!selectedId) return;
    setScheduleLoading(true);
    setScheduleResult(null);
    try {
      await scheduleEmails(selectedId, null, 'mon,tue,wed,thu,fri', scheduleTime);
      setScheduleResult({ success: true, message: 'Email schedule created successfully!' });
      loadSchedules();
    } catch (err) {
      setScheduleResult({ success: false, error: err.message });
    } finally {
      setScheduleLoading(false);
    }
  };

  const handleDeleteSchedule = async (id) => {
    try {
      await deleteScheduledEmail(id);
      setSchedules(prev => prev.filter(s => s.id !== id));
    } catch (err) {
      console.error('Failed to delete schedule:', err);
    }
  };

  const formatDays = (daysStr) => {
    if (!daysStr) return '';
    const dayMap = { mon: 'Mon', tue: 'Tue', wed: 'Wed', thu: 'Thu', fri: 'Fri' };
    const activeDays = daysStr.split(',').map(d => d.trim());
    const order = ['mon', 'tue', 'wed', 'thu', 'fri'];
    return order.filter(d => activeDays.includes(d)).map(d => dayMap[d]).join(', ');
  };

  const sendButtonLabel = loading
    ? 'Sending…'
    : dayMode === 'all'
      ? `Send All ${sessionEmails.length || ''} Email(s) Now`
      : `Send Day ${dayMode} — ${countForTopicDay(parseInt(dayMode, 10))} email(s) across all tracks`;

  const alertClass = result?.success ? 'alert-success' : 'alert-error';

  return (
    <div className="fade-up">
      <div className="page-header">
        <div>
          <h2>Send Emails</h2>
          <p className="page-subtitle">Send emails now or schedule them for later</p>
        </div>
      </div>

      <div className="page-body flex-col gap-16">
        {/* Tab Switcher */}
        <div className="tab-switcher">
          <button
            type="button"
            className={`tab-btn ${activeTab === 'send' ? 'tab-active' : ''}`}
            onClick={() => setActiveTab('send')}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><line x1="22" y1="2" x2="11" y2="13" /><polygon points="22 2 15 22 11 13 2 9 22 2" /></svg>
            Manual Send
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'schedule' ? 'tab-active' : ''}`}
            onClick={() => setActiveTab('schedule')}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="10" /><polyline points="12 6 12 12 16 14" /></svg>
            Schedule Email
          </button>
        </div>

        {/* ──── Send Now Tab ──── */}
        {activeTab === 'send' && (
          <div className="fade-up">
            <div className="card flex-col gap-16">
              {sessions.length === 0 ? (
                <div className="empty-state">
                  <p>No sessions with generated emails. Run the pipeline first.</p>
                </div>
              ) : (
              <>
              <div className="form-group">
                <label className="form-label">Session</label>
                <select className="select-input" value={selectedId} onChange={e => setSelectedId(e.target.value)}>
                  {sessions.map(s => (
                    <option key={s.session_id} value={s.session_id}>
                      {formatSessionLabel(s)} ({s.email_count} emails)
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label className="form-label">Which Day(s)?</label>
                <p className="text-sm text-muted" style={{ marginBottom: 8 }}>
                  Each day sends <strong>all topic tracks</strong> for that learning day
                  (e.g. Day 1 sends every topic&apos;s Day 1 email).
                </p>
                <div className="flex gap-8" style={{ flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    className={`btn ${dayMode === 'all' ? 'btn-primary' : 'btn-ghost'}`}
                    onClick={() => setDayMode('all')}
                  >
                    All Days ({sessionEmails.length || '…'})
                  </button>
                  {dayOptions.map(d => (
                    <button
                      type="button"
                      key={d}
                      className={`btn ${dayMode === String(d) ? 'btn-primary' : 'btn-ghost'}`}
                      onClick={() => setDayMode(String(d))}
                    >
                      Day {d} ({countForTopicDay(d)})
                    </button>
                  ))}
                </div>
              </div>

              <button
                type="button"
                className="btn btn-primary btn-lg"
                onClick={handleSend}
                disabled={loading || !selectedId || sessionEmails.length === 0}
                style={{ alignSelf: 'flex-start' }}
              >
                {sendButtonLabel}
              </button>

              <div className="alert alert-info">
                <strong>Who receives these emails?</strong>
                <ul style={{ margin: '8px 0 0', paddingLeft: 18 }}>
                  <li><strong>To:</strong> addresses in <code>recipients.json</code> → <code>to</code></li>
                  <li><strong>CC:</strong> addresses in <code>recipients.json</code> → <code>cc</code> (one copy per email, on the first send only)</li>
                  <li>Corporate inboxes may quarantine mail — check spam/quarantine</li>
                </ul>
              </div>
              </>
              )}
            </div>

            {result && (
              <div className={`alert ${alertClass}`} style={{ marginTop: 16 }}>
                {result.success ? (
                  <div>
                    <strong>
                      {result.data.sent_count} email(s) accepted by SMTP for{' '}
                      {result.data.delivered_to?.length || 0} primary recipient(s)
                    </strong>
                    <p className="text-sm" style={{ marginTop: 4 }}>
                      From: <strong>{result.data.from_email}</strong>
                    </p>
                    <p className="text-sm" style={{ marginTop: 4 }}>
                      To: {result.data.delivered_to?.join(', ') || 'none'}
                    </p>
                    {result.data.cc_recipients?.length > 0 && (
                      <p className="text-sm" style={{ marginTop: 4 }}>
                        CC: {result.data.cc_recipients.join(', ')}
                      </p>
                    )}
                    <p className="text-sm" style={{ marginTop: 8 }}>
                      If inboxes are empty, check <strong>Spam/Junk</strong> — especially for
                      corporate addresses receiving mail from a personal account.
                    </p>
                    {result.data.errors?.length > 0 && (
                      <div className="text-sm" style={{ marginTop: 8, color: 'var(--error)' }}>
                        <strong>{result.data.error_count} send failure(s):</strong>
                        <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
                          {result.data.errors.map((err, idx) => (
                            <li key={idx}>
                              {err.track_topic ? `${err.track_topic} — ` : ''}
                              Day {err.topic_day ?? err.day} → {err.recipient}: {err.error}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                ) : (
                  <span>Failed: {result.error}</span>
                )}
              </div>
            )}
          </div>
        )}

        {/* ──── Schedule Email Tab ──── */}
        {activeTab === 'schedule' && (
          <div className="fade-up">
            {scheduleResult && (
              <div className={`alert ${scheduleResult.success ? 'alert-success' : 'alert-error'}`}>
                {scheduleResult.success ? (
                  <span>{scheduleResult.message}</span>
                ) : (
                  <span>Failed: {scheduleResult.error}</span>
                )}
              </div>
            )}

            <div className="card flex-col gap-16">
              <div className="schedule-header">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="18" rx="2" ry="2" /><line x1="16" y1="2" x2="16" y2="6" /><line x1="8" y1="2" x2="8" y2="6" /><line x1="3" y1="10" x2="21" y2="10" /></svg>
                <div>
                  <h3 style={{ fontSize: 15, fontWeight: 700, color: 'var(--text)' }}>Create Schedule</h3>
                  <p className="text-sm text-muted">Configure automated email delivery on specific days and times</p>
                </div>
              </div>

              <div className="form-group">
                <label className="form-label">Session</label>
                <select className="select-input" value={selectedId} onChange={e => setSelectedId(e.target.value)}>
                  {sessions.map(s => (
                    <option key={s.session_id} value={s.session_id}>
                      {formatSessionLabel(s)} ({s.email_count} emails)
                    </option>
                  ))}
                </select>
              </div>


              <div className="form-group">
                <label className="form-label">Send Time</label>
                <div className="time-picker-wrap">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--text-muted)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="10" /><polyline points="12 6 12 12 16 14" /></svg>
                  <input
                    type="time"
                    className="form-input time-input"
                    value={scheduleTime}
                    onChange={e => setScheduleTime(e.target.value)}
                  />
                </div>
              </div>

              <div className="alert alert-info">
                <strong>How scheduling works</strong>
                <ul style={{ margin: '8px 0 0', paddingLeft: 18 }}>
                  <li>Mon → all tracks&apos; Day 1, Tue → Day 2, Wed → Day 3, Thu → Day 4, Fri → Day 5</li>
                  <li>Recipients are loaded from <code>recipients.json</code></li>
                  <li>Timezone: <strong>Asia/Kolkata (IST)</strong></li>
                </ul>
              </div>

              <button
                className="btn btn-primary btn-lg"
                onClick={handleSchedule}
                disabled={scheduleLoading || !selectedId}
              >
                {scheduleLoading ? 'Creating…' : 'Create Schedule'}
              </button>
            </div>

            {/* Active Schedules List */}
            <div className="card" style={{ marginTop: 20 }}>
              <div className="flex justify-between items-center" style={{ marginBottom: 16 }}>
                <span className="card-title">Active Schedules</span>
                <button className="btn btn-ghost btn-sm" onClick={loadSchedules} disabled={schedulesLoading}>
                  {schedulesLoading ? 'Refreshing…' : 'Refresh'}
                </button>
              </div>

              {schedulesLoading ? (
                <p className="text-muted text-sm">Loading schedules…</p>
              ) : schedules.length === 0 ? (
                <div className="empty-state" style={{ minHeight: 120 }}>
                  <p>No schedules configured yet.</p>
                </div>
              ) : (
                <div className="flex-col gap-8">
                  {schedules.map(sch => (
                    <div key={sch.id} className="schedule-card">
                      <div className="schedule-card-left">
                        <div className="schedule-time-badge">
                          {sch.send_time}
                        </div>
                        <div className="schedule-card-info">
                          <p className="text-sm font-bold">
                            {sch.day ? `Day ${sch.day} (all tracks)` : 'All Days (sequential by topic day)'}
                          </p>
                          <p className="text-xs text-muted">
                            Session: {sch.session_name || formatSessionLabel({ session_id: sch.session_id })} · {formatDays(sch.days_of_week)}
                          </p>
                          {sch.last_sent_at && (
                            <p className="text-xs text-muted">
                              Last sent: {new Date(sch.last_sent_at).toLocaleString('en-IN')}
                            </p>
                          )}
                        </div>
                      </div>
                      <div className="schedule-card-actions">
                        <span className={`badge ${sch.active ? 'badge-green' : 'badge-red'}`}>
                          {sch.active ? 'Active' : 'Inactive'}
                        </span>
                        <button
                          className="btn btn-danger btn-sm"
                          onClick={() => handleDeleteSchedule(sch.id)}
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
