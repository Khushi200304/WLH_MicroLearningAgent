// Use same-origin /api in dev (Vite proxy → 127.0.0.1:8000).
// localhost:8000 can hang on Windows when uvicorn binds IPv4 only.
const BASE = import.meta.env.VITE_API_BASE_URL ?? '';

function getToken() {
  return localStorage.getItem('wlh_token');
}

function authHeaders() {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...authHeaders(),
      ...(options.headers || {}),
    },
    ...options,
  });

  if (res.status === 401) {
    logout();
    window.location.href = '/login';
    return;
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    const detail = err.detail;
    throw new Error(
      typeof detail === 'string' ? detail : JSON.stringify(detail) || `HTTP ${res.status}`
    );
  }

  return res.json();
}

function readSSE(res, onMessage, onDone, onError) {
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  const read = async () => {
    const { done, value } = await reader.read();
    if (done) { onDone(); return; }
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop();
    for (const line of lines) {
      if (line.startsWith('data:')) {
        try {
          const payload = JSON.parse(line.slice(5).trim());
          onMessage(payload.message, 'message');
        } catch { /* ignore */ }
      }
      if (line.startsWith('event:')) {
        const evt = line.slice(6).trim();
        if (evt === 'done') onDone();
        if (evt === 'error') onError('Pipeline error — see logs');
      }
    }
    read();
  };
  read();
}

// ─── Auth ─────────────────────────────────────────────────────────────────

export async function login(username, password) {
  const body = new URLSearchParams({ username, password });
  const res = await fetch(`${BASE}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Login failed');
  }
  const data = await res.json();
  localStorage.setItem('wlh_token', data.access_token);
  localStorage.setItem('wlh_user', data.username);
  localStorage.setItem('wlh_role', data.role);
  return data;
}

export async function getMe() {
  return request('/api/auth/me');
}

export function getRole() {
  return localStorage.getItem('wlh_role');
}

export function isLoggedIn() {
  return !!getToken();
}

export function logout() {
  localStorage.removeItem('wlh_token');
  localStorage.removeItem('wlh_user');
  localStorage.removeItem('wlh_role');
}

// ─── Shared ───────────────────────────────────────────────────────────────

export async function getEmails(sessionId = null) {
  const qs = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : '';
  return request(`/api/emails${qs}`);
}

export async function getEmail(sessionId, day) {
  return request(`/api/emails/${encodeURIComponent(sessionId)}/${day}`);
}

// ─── Admin ────────────────────────────────────────────────────────────────

export async function getAdminSessions() {
  return request('/api/admin/sessions');
}

export async function getAdminSessionPipelineState(sessionId) {
  return request(`/api/admin/sessions/${encodeURIComponent(sessionId)}/pipeline-state`);
}

export async function uploadFiles(transcriptFiles, pptFiles, sessionId = null) {
  const form = new FormData();
  if (transcriptFiles) {
    for (const f of transcriptFiles) form.append('transcript_files', f);
  }
  if (pptFiles) {
    for (const f of pptFiles) form.append('ppt_files', f);
  }
  if (sessionId) form.append('session_id', sessionId);

  const res = await fetch(`${BASE}/api/admin/transcripts/upload`, {
    method: 'POST',
    headers: authHeaders(),
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Upload failed');
  }
  return res.json();
}

export function extractAdminTopics(sessionId, onMessage, onDone, onError, onTopicsExtracted) {
  fetch(`${BASE}/api/admin/sessions/${encodeURIComponent(sessionId)}/extract-topics`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${getToken()}` },
  }).then(async (res) => {
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      onError(err.detail || 'Extract topics failed to start');
      return;
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    const read = async () => {
      const { done, value } = await reader.read();
      if (done) { onDone(); return; }
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop();
      let currentEvent = 'message';
      for (const line of lines) {
        if (line.startsWith('event:')) {
          currentEvent = line.slice(6).trim();
          if (currentEvent === 'done') onDone();
          if (currentEvent === 'error') onError('Pipeline error — see logs');
          continue;
        }
        if (line.startsWith('data:')) {
          try {
            const payload = JSON.parse(line.slice(5).trim());
            if (currentEvent === 'topics_extracted' && payload.topics) {
              if (onTopicsExtracted) onTopicsExtracted(payload.topics);
            } else if (payload.topics) {
              if (onTopicsExtracted) onTopicsExtracted(payload.topics);
            } else if (payload.message) {
              onMessage(payload.message, 'message');
            }
          } catch { /* ignore */ }
        }
      }
      read();
    };
    read();
  }).catch((err) => onError(err.message));
}

export function generateAdminPlan(sessionId, selectedTopics, onMessage, onDone, onError) {
  fetch(`${BASE}/api/admin/sessions/${encodeURIComponent(sessionId)}/generate-plan`, {
    method: 'POST',
    headers: { 
      'Content-Type': 'application/json',
      Authorization: `Bearer ${getToken()}` 
    },
    body: JSON.stringify({ selected_topics: selectedTopics })
  }).then(async (res) => {
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      onError(err.detail || 'Generate plan failed to start');
      return;
    }
    readSSE(res, onMessage, onDone, onError);
  }).catch((err) => onError(err.message));
}

export async function getAdminPipelineStatus() {
  return request('/api/admin/pipeline/status');
}

export async function sendGenericEmails(sessionId, day = null) {
  return request('/api/admin/emails/send-generic', {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId, day }),
  });
}

/** @deprecated Use sendGenericEmails — kept for legacy Send Email pages */
export async function sendEmails(sessionId, day = null) {
  return sendGenericEmails(sessionId, day);
}

/** @deprecated Use getAdminSessions — kept for legacy Send Email pages */
export async function getSessions() {
  return getAdminSessions();
}

// ─── Schedule Emails ──────────────────────────────────────────────────────

export async function scheduleEmails(sessionId, day = null, daysOfWeek = 'mon,tue,wed,thu,fri', sendTime = '09:00') {
  return request('/api/admin/emails/schedule', {
    method: 'POST',
    body: JSON.stringify({
      session_id: sessionId,
      day,
      days_of_week: daysOfWeek,
      send_time: sendTime,
    }),
  });
}

export async function getScheduledEmails() {
  return request('/api/admin/emails/schedules');
}

export async function deleteScheduledEmail(scheduleId) {
  return request(`/api/admin/emails/schedules/${scheduleId}`, { method: 'DELETE' });
}
