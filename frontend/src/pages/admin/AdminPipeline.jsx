import { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { getAdminSessions, getAdminPipelineStatus, getAdminSessionPipelineState, extractAdminTopics, generateAdminPlan } from '../../api';
import { formatSessionLabel } from '../../utils/sessionLabel';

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

function topicKey(topic) {
  return `${topic?.file_name || ''}::${topic?.main_topic || ''}`;
}

function indicesForSelectedTopics(allTopics, selectedTopics) {
  if (!Array.isArray(allTopics) || allTopics.length === 0) return new Set();
  if (!Array.isArray(selectedTopics) || selectedTopics.length === 0) {
    return new Set(allTopics.map((_, i) => i));
  }

  const selectedKeys = new Set(selectedTopics.map(topicKey));
  const selectedMainTopics = new Set(
    selectedTopics
      .map((topic) => (topic?.main_topic || '').trim().toLowerCase())
      .filter(Boolean)
  );

  const indices = new Set();
  allTopics.forEach((topic, index) => {
    const key = topicKey(topic);
    const mainTopic = (topic?.main_topic || '').trim().toLowerCase();
    if (selectedKeys.has(key) || (mainTopic && selectedMainTopics.has(mainTopic))) {
      indices.add(index);
    }
  });
  return indices;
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
      setSelectedTopicIndices(indicesForSelectedTopics(topics, state?.selected_topics));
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
        <div className="card pipeline-card">
          <div className="form-group pipeline-session-select">
            <label className="form-label">Session</label>
            <select className="select-input" value={selectedId} onChange={e => setSelectedId(e.target.value)} disabled={running}>
              <option value="">Select session…</option>
              {sessions.map(s => (
                <option key={s.session_id} value={s.session_id}>
                  {formatSessionLabel(s)} — {s.status} ({s.email_count} emails)
                </option>
              ))}
            </select>
          </div>

          {loadingSession && (
            <p className="text-sm text-muted pipeline-loading">Loading session state…</p>
          )}

          {showExtractStep && (
            <div className="pipeline-step">
              <p className="text-sm text-muted">
                Choose a session above, then extract topics from its uploaded transcript.
              </p>
              <button className="btn btn-primary btn-lg" onClick={handleExtract} disabled={running || !selectedId || loadingSession}>
                {running ? 'Extracting Topics…' : 'Step 1: Extract Topics'}
              </button>
            </div>
          )}

          {showTopicPicker && (
            <div className="topic-picker">
              <div className="topic-picker-header">
                <h3>Step 2: Select topic(s) for the plan</h3>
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

              <div className="topic-list">
                {extractedTopics.map((topic, i) => {
                  const selected = selectedTopicIndices.has(i);
                  return (
                    <label
                      key={`${topic.file_name || i}-${i}`}
                      className={`topic-card${selected ? ' selected' : ''}${running ? ' disabled' : ''}`}
                    >
                      <div className="topic-card-row">
                        <input
                          type="checkbox"
                          checked={selected}
                          disabled={running}
                          onChange={() => toggleTopic(i)}
                        />
                        <div className="topic-card-body">
                          <strong>{topicLabel(topic)}</strong>
                          {topic.speaker_name && (
                            <span className="text-sm text-muted topic-card-speaker">
                              — {topic.speaker_name}
                            </span>
                          )}
                          <p className="topic-card-summary">{topicSummary(topic)}</p>
                          {subtopicList(topic) && (
                            <p className="topic-card-subtopics">Subtopics: {subtopicList(topic)}</p>
                          )}
                        </div>
                      </div>
                    </label>
                  );
                })}
              </div>

              <div className="pipeline-actions">
                <button
                  className="btn btn-primary btn-lg"
                  onClick={handleGenerate}
                  disabled={running || selectedTopicIndices.size === 0}
                >
                  {running ? (
                    'Generating Plan & Emails…'
                  ) : (
                    <>
                      Step 3: Generate Plan
                      <span className="btn-count">
                        ({selectedTopicIndices.size} topic{selectedTopicIndices.size === 1 ? '' : 's'})
                      </span>
                    </>
                  )}
                </button>
                {!running && (
                  <button className="btn btn-ghost" onClick={() => { setStage('initial'); setExtractedTopics([]); setSelectedTopicIndices(new Set()); }}>
                    Re-extract topics
                  </button>
                )}
              </div>
            </div>
          )}

          {stage === 'done' && (
            <div className="pipeline-status">
              <span className="badge badge-green">Pipeline Completed!</span>
            </div>
          )}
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
