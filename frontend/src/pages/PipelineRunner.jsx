import { useEffect, useRef, useState } from 'react';
import { getPipelineStatus, runPipeline } from '../api';

export default function PipelineRunner() {
  const [running, setRunning]     = useState(false);
  const [logs, setLogs]           = useState([]);
  const [focusInput, setFocusInput] = useState('');
  const [focusAreas, setFocusAreas] = useState([]);
  const [done, setDone]           = useState(false);
  const logRef = useRef(null);

  useEffect(() => {
    getPipelineStatus()
      .then(s => setRunning(s?.running || false))
      .catch(console.error);
  }, []);

  useEffect(() => {
    if (logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight;
    }
  }, [logs]);

  const addFocusArea = () => {
    const val = focusInput.trim();
    if (val && !focusAreas.includes(val)) {
      setFocusAreas(prev => [...prev, val]);
    }
    setFocusInput('');
  };

  const removeFocusArea = (area) => {
    setFocusAreas(prev => prev.filter(a => a !== area));
  };

  const handleRun = () => {
    setLogs([]);
    setDone(false);
    setRunning(true);

    runPipeline(
      focusAreas,
      (msg, type) => setLogs(prev => [...prev, { msg, type: type || 'message' }]),
      () => { setRunning(false); setDone(true); },
      (err) => { setRunning(false); setLogs(prev => [...prev, { msg: err, type: 'error' }]); }
    );
  };

  return (
    <div className="fade-up">
      <div className="page-header">
        <div>
          <h2>⚡ Pipeline Runner</h2>
          <p className="page-subtitle">Trigger the full Phase 1→3 AI pipeline from the UI</p>
        </div>
        {running && (
          <div className="flex gap-8 items-center">
            <div className="progress-bar" style={{ width: 120 }}>
              <div className="progress-fill" style={{ width: '100%' }} />
            </div>
            <span className="badge badge-yellow">Running…</span>
          </div>
        )}
      </div>

      <div className="page-body flex-col gap-16">
        {/* Focus areas */}
        <div className="card">
          <h3 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12 }}>Focus Areas</h3>
          <p className="text-sm text-muted" style={{ marginBottom: 12 }}>
            Optional: add topic focus areas to guide the learning plan. Leave empty for auto-detection.
          </p>

          <div className="flex gap-8" style={{ marginBottom: 10 }}>
            <input
              id="focus-input"
              className="form-input"
              type="text"
              placeholder="e.g. Agent Hooks, Copilot Studio…"
              value={focusInput}
              onChange={e => setFocusInput(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && addFocusArea()}
              disabled={running}
              style={{ flex: 1 }}
            />
            <button id="add-focus-btn" className="btn btn-ghost" onClick={addFocusArea} disabled={running}>
              + Add
            </button>
          </div>

          {focusAreas.length > 0 && (
            <div className="tag-list">
              {focusAreas.map(area => (
                <span key={area} className="tag">
                  {area}
                  <span className="tag-remove" onClick={() => removeFocusArea(area)}>×</span>
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Pipeline steps */}
        <div className="card">
          <span className="card-title" style={{ display: 'block', marginBottom: 12 }}>What happens</span>
          <div className="flex-col gap-8">
            {[
              { step: '1', label: 'Transcript Processing', desc: 'Extracts text and speaker info from DOCX files in docs/' },
              { step: '2', label: 'Topic Extraction', desc: 'LLM identifies key topics and subtopics per session' },
              { step: '3', label: 'Learning Planning', desc: 'Creates a 4-day micro-learning path aligned to focus areas' },
              { step: '4', label: 'Knowledge Enrichment', desc: 'Fetches GFG and MS Learn resources for each lesson' },
              { step: '5', label: 'Email Generation', desc: 'Writes 4 polished micro-learning email drafts' },
            ].map(s => (
              <div key={s.step} className="flex gap-12 items-center" style={{ padding: '8px 0', borderBottom: '1px solid var(--border)' }}>
                <div className="email-day-badge" style={{ width: 28, height: 28, fontSize: 11, flexShrink: 0 }}>{s.step}</div>
                <div>
                  <p className="text-sm font-bold">{s.label}</p>
                  <p className="text-xs text-muted">{s.desc}</p>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Run button */}
        <div className="flex gap-12 items-center">
          <button
            id="run-pipeline-btn"
            className="btn btn-primary btn-lg"
            onClick={handleRun}
            disabled={running}
          >
            {running ? '⏳ Pipeline Running…' : '🚀 Run Full Pipeline'}
          </button>
          {done && <span className="badge badge-green">✅ Completed!</span>}
        </div>

        {/* Log console */}
        {logs.length > 0 && (
          <div>
            <span className="card-title" style={{ display: 'block', marginBottom: 8 }}>Pipeline Logs</span>
            <div className="log-console" ref={logRef}>
              {logs.map((log, i) => (
                <p
                  key={i}
                  className={`log-line ${log.type === 'error' ? 'log-error' : log.type === 'done' ? 'log-done' : log.type === 'start' ? 'log-start' : ''}`}
                >
                  {'>'} {log.msg}
                </p>
              ))}
              {running && <p className="log-line" style={{ opacity: 0.5 }}>{'>'} ▌</p>}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
