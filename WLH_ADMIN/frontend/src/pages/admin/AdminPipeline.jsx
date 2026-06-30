import { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { getAdminSessions, getAdminPipelineStatus, getAdminSessionPipelineState, extractAdminTopics, generateAdminPlan } from '../../api';

function topicLabel(topic) {
  return topic.main_topic || topic.presentation_title || topic.file_name || 'Untitled Topic';
}

function topicSummary(topic) {
  const raw = topic.five_line_summary;
  if (Array.isArray(raw)) return raw.join(' ');
  if (raw && typeof raw === 'object') return JSON.stringify(raw);
  return raw || '';
}

function subtopicList(topic) {
  return (topic.key_subtopics || [])
    .map((st) => (typeof st === 'object' ? st.title : st))
    .filter(Boolean)
    .join(', ');
}

export default function AdminPipeline() {
  const location = useLocation();
  const [sessions, setSessions] = useState([]);
  const [selectedId, setSelectedId] = useState(location.state?.sessionId || '');
  const [running, setRunning] = useState(false);
  const [logs, setLogs] = useState([]);

  const [stage, setStage] = useState('initial');
  const [extractedTopics, setExtractedTopics] = useState([]);
  const [selectedTopicIndices, setSelectedTopicIndices] = useState(new Set());
  const [loadingSession, setLoadingSession] = useState(false);

  const logRef = useRef(null);

  const applySessionState = (state) => {
    const topics = Array.isArray(state?.extracted_topics) ? state.extracted_topics : [];
    if (topics.length > 0) {
      setExtractedTopics(topics);
      setSelectedTopicIndices(new Set(topics.map((_, i) => i)));
      setStage(state?.has_emails ? 'done' : 'extracted');
    } else {
      setExtractedTopics([]);
      setSelectedTopicIndices(new Set());
      setStage('initial');
    }
  };

  const loadSessionPipelineState = (sessionId) => {
    if (!sessionId) {
      applySessionState(null);
      return;
    }
    setLoadingSession(true);
    getAdminSessionPipelineState(sessionId)
      .then(applySessionState)
      .catch((err) => {
        console.error(err);
        applySessionState(null);
      })
      .finally(() => setLoadingSession(false));
  };

  useEffect(() => {
    getAdminSessions().then(s => {
      setSessions(s || []);
      if (!selectedId && s?.length) setSelectedId(s[0].session_id);
    }).catch(console.error);
    getAdminPipelineStatus().then(p => setRunning(p?.running || false)).catch(console.error);
  }, []);

  useEffect(() => {
    if (running) return;
    loadSessionPipelineState(selectedId);
  }, [selectedId]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logs]);

  const toggleTopic = (index) => {
    setSelectedTopicIndices((prev) => {
      const next = new Set(prev);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
  };

  const selectAllTopics = () => {
    setSelectedTopicIndices(new Set(extractedTopics.map((_, i) => i)));
  };

  const clearTopicSelection = () => {
    setSelectedTopicIndices(new Set());
  };

  const handleExtract = () => {
    if (!selectedId) return;
    setLogs([]);
    setStage('extracting');
    setRunning(true);
    setExtractedTopics([]);
    setSelectedTopicIndices(new Set());

    extractAdminTopics(
      selectedId,
      (msg) => setLogs(prev => [...prev, { msg, type: 'message' }]),
      () => {
        setRunning(false);
        setStage((prev) => (prev === 'extracting' ? 'initial' : prev));
      },
      (err) => {
        setRunning(false);
        setStage('initial');
        setLogs(prev => [...prev, { msg: err, type: 'error' }]);
      },
      (topics) => {
        const list = Array.isArray(topics) ? topics : [];
        setExtractedTopics(list);
        setSelectedTopicIndices(new Set(list.map((_, i) => i)));
        setStage('extracted');
        setRunning(false);
      }
    );
  };

  const handleGenerate = () => {
    if (!selectedId || selectedTopicIndices.size === 0) return;
    setRunning(true);
    setStage('running_plan');

    const topicsToSend = [...selectedTopicIndices]
      .sort((a, b) => a - b)
      .map((i) => extractedTopics[i]);

    generateAdminPlan(
      selectedId,
      topicsToSend,
      (msg) => setLogs(prev => [...prev, { msg, type: 'message' }]),
      () => { setRunning(false); setStage('done'); },
      (err) => {
        setRunning(false);
        setStage('extracted');
        setLogs(prev => [...prev, { msg: err, type: 'error' }]);
      }
    );
  };

  const showTopicPicker = extractedTopics.length > 0 && (stage === 'extracted' || stage === 'running_plan' || stage === 'done');
  const showExtractStep = extractedTopics.length === 0 && (stage === 'initial' || stage === 'extracting');

  return (
    <div className="fade-up">
      <div className="page-header">
        <div>
          <h2>Run Pipeline</h2>
          <p className="page-subtitle">Extract topics, select one or more sessions, then generate the learning plan and emails</p>
        </div>
        {running && <span className="badge badge-yellow">Running…</span>}
      </div>

      <div className="page-body flex-col gap-16">
        <div className="card">
          <div className="form-group">
            <label className="form-label">Session</label>
            <select className="select-input" value={selectedId} onChange={e => setSelectedId(e.target.value)} disabled={running}>
              <option value="">Select session…</option>
              {sessions.map(s => (
                <option key={s.session_id} value={s.session_id}>
                  {s.session_id.slice(0, 16)}… — {s.status} ({s.email_count} emails)
                </option>
              ))}
            </select>
          </div>

          {loadingSession && (
            <p className="text-sm text-muted" style={{ marginBottom: 12 }}>Loading session state…</p>
          )}

          {showExtractStep && (
            <button className="btn btn-primary btn-lg" onClick={handleExtract} disabled={running || !selectedId || loadingSession}>
              {running ? 'Extracting Topics…' : 'Step 1: Extract Topics'}
            </button>
          )}

          {showTopicPicker && (
            <div style={{ marginTop: '20px' }}>
              <div className="flex gap-12" style={{ alignItems: 'center', marginBottom: '12px' }}>
                <h3 style={{ margin: 0 }}>Step 2: Select topic(s) for the plan</h3>
                {stage === 'done' && (
                  <span className="badge badge-green">Emails already generated — re-run to replace</span>
                )}
                <button type="button" className="btn btn-ghost btn-sm" onClick={selectAllTopics} disabled={running}>
                  Select all
                </button>
                <button type="button" className="btn btn-ghost btn-sm" onClick={clearTopicSelection} disabled={running}>
                  Clear
                </button>
                <span className="text-sm text-muted">
                  {selectedTopicIndices.size} of {extractedTopics.length} selected
                </span>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                {extractedTopics.map((topic, i) => {
                  const selected = selectedTopicIndices.has(i);
                  return (
                    <label
                      key={`${topic.file_name || i}-${i}`}
                      style={{
                        border: selected ? '2px solid #0052cc' : '1px solid #ccc',
                        padding: '10px',
                        borderRadius: '5px',
                        cursor: running ? 'default' : 'pointer',
                        background: selected ? '#eaf2ff' : 'white',
                        display: 'block',
                      }}
                    >
                      <div style={{ display: 'flex', gap: '10px', alignItems: 'flex-start' }}>
                        <input
                          type="checkbox"
                          checked={selected}
                          disabled={running}
                          onChange={() => toggleTopic(i)}
                          style={{ marginTop: '4px' }}
                        />
                        <div>
                          <strong>{topicLabel(topic)}</strong>
                          {topic.speaker_name && (
                            <span className="text-sm text-muted" style={{ marginLeft: 8 }}>
                              — {topic.speaker_name}
                            </span>
                          )}
                          <p style={{ margin: '5px 0', fontSize: '14px', color: '#555' }}>{topicSummary(topic)}</p>
                          {subtopicList(topic) && (
                            <p style={{ fontSize: '12px', color: '#777' }}>Subtopics: {subtopicList(topic)}</p>
                          )}
                        </div>
                      </div>
                    </label>
                  );
                })}
              </div>

              <div className="flex gap-12" style={{ marginTop: '20px' }}>
                <button
                  className="btn btn-primary btn-lg"
                  onClick={handleGenerate}
                  disabled={running || selectedTopicIndices.size === 0}
                >
                  {running ? 'Generating Plan & Emails…' : `Step 3: Generate Plan (${selectedTopicIndices.size} topic${selectedTopicIndices.size === 1 ? '' : 's'})`}
                </button>
                {!running && (
                  <button className="btn btn-ghost" onClick={() => { setStage('initial'); setExtractedTopics([]); setSelectedTopicIndices(new Set()); }}>
                    Re-extract topics
                  </button>
                )}
              </div>
            </div>
          )}

          {stage === 'done' && <span className="badge badge-green" style={{ marginLeft: 12 }}>Pipeline Completed!</span>}
        </div>

        {logs.length > 0 && (
          <div className="log-console" ref={logRef}>
            {logs.map((log, i) => (
              <p key={i} className={`log-line ${log.type === 'error' ? 'log-error' : ''}`}>
                {'>'} {log.msg}
              </p>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
