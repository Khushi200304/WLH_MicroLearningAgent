import { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { getAdminSessions, getAdminPipelineStatus, extractAdminTopics, generateAdminPlan } from '../../api';

export default function AdminPipeline() {
  const location = useLocation();
  const [sessions, setSessions] = useState([]);
  const [selectedId, setSelectedId] = useState(location.state?.sessionId || '');
  const [running, setRunning] = useState(false);
  const [logs, setLogs] = useState([]);
  
  // Pipeline State
  const [stage, setStage] = useState('initial'); // 'initial', 'extracted', 'done'
  const [extractedTopics, setExtractedTopics] = useState([]);
  const [selectedTopicIndex, setSelectedTopicIndex] = useState(-1);
  
  const logRef = useRef(null);

  useEffect(() => {
    getAdminSessions().then(s => {
      setSessions(s || []);
      if (!selectedId && s?.length) setSelectedId(s[0].session_id);
    }).catch(console.error);
    getAdminPipelineStatus().then(p => setRunning(p?.running || false)).catch(console.error);
  }, []);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logs]);

  const handleExtract = () => {
    if (!selectedId) return;
    setLogs([]);
    setStage('initial');
    setRunning(true);
    setExtractedTopics([]);
    setSelectedTopicIndex(-1);

    extractAdminTopics(
      selectedId,
      (msg) => setLogs(prev => [...prev, { msg, type: 'message' }]),
      () => { 
        setRunning(false); 
        if (extractedTopics.length > 0) {
          setStage('extracted');
        }
      },
      (err) => { setRunning(false); setLogs(prev => [...prev, { msg: err, type: 'error' }]); },
      (topics) => {
        setExtractedTopics(topics);
        setStage('extracted');
      }
    );
  };

  const handleGenerate = () => {
    if (!selectedId || selectedTopicIndex < 0) return;
    setRunning(true);
    setStage('running_plan');
    
    const topicToSend = extractedTopics[selectedTopicIndex];

    generateAdminPlan(
      selectedId,
      topicToSend,
      (msg) => setLogs(prev => [...prev, { msg, type: 'message' }]),
      () => { setRunning(false); setStage('done'); },
      (err) => { setRunning(false); setLogs(prev => [...prev, { msg: err, type: 'error' }]); }
    );
  };

  return (
    <div className="fade-up">
      <div className="page-header">
        <div>
          <h2>Run Pipeline</h2>
          <p className="page-subtitle">Generate a 5-day learning plan and emails from uploaded transcripts</p>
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

          {stage === 'initial' && (
            <button className="btn btn-primary btn-lg" onClick={handleExtract} disabled={running || !selectedId}>
              {running ? 'Extracting Topics…' : 'Step 1: Extract Topics'}
            </button>
          )}

          {stage === 'extracted' && (
             <div style={{ marginTop: '20px' }}>
                <h3>Step 2: Select a Topic to Generate Plan</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', marginTop: '10px' }}>
                  {extractedTopics.map((topic, i) => (
                    <div 
                      key={i} 
                      onClick={() => setSelectedTopicIndex(i)}
                      style={{
                        border: selectedTopicIndex === i ? '2px solid #0052cc' : '1px solid #ccc',
                        padding: '10px',
                        borderRadius: '5px',
                        cursor: 'pointer',
                        background: selectedTopicIndex === i ? '#eaf2ff' : 'white'
                      }}
                    >
                      <strong>{topic.main_topic || topic.presentation_title || 'Untitled Topic'}</strong>
                      <p style={{ margin: '5px 0', fontSize: '14px', color: '#555' }}>{topic.five_line_summary}</p>
                      <p style={{ fontSize: '12px', color: '#777' }}>Subtopics: {topic.key_subtopics?.map(st => st.title).join(', ')}</p>
                    </div>
                  ))}
                </div>
                <button 
                  className="btn btn-primary btn-lg" 
                  onClick={handleGenerate} 
                  disabled={running || selectedTopicIndex < 0}
                  style={{ marginTop: '20px' }}
                >
                  {running ? 'Generating Plan & Emails…' : 'Step 3: Generate 5-Day Plan'}
                </button>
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
