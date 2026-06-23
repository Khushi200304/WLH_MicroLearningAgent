# WLH Micro-Learning

Turn Weekly Learning Hour (WLH) DOCX transcripts into 5-day micro-learning emails with Admin and PM dashboards.

## Quick start

### 1. Backend

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
copy recipients.json.example recipients.json
# Edit .env (GROQ_API_KEY, etc.) and recipients.json
cd src
uvicorn api.main:app --reload --port 8000
```

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 — login: `admin` / `wlh2024` or `pm1` / `wlh2024`.

## Docs

- `WORKFLOW.md` — end-to-end workflows, **AI agents**, and app flow diagrams
- `ARCHITECTURE.md` — tech stack and file reference

## Requirements

- SMTP mailbox credentials configured in `.env` (see `SMTP_*` variables)
- Groq API key (or Ollama) for LLM calls
