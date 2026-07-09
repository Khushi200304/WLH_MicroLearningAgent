export function formatSessionLabel(session) {
  if (!session) return '';
  const name = (session.session_name || '').trim();
  if (name) return name;
  const id = session.session_id || '';
  return id.length > 16 ? `${id.slice(0, 16)}…` : id;
}
