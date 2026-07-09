# WLH Micro-Learning Agent

AI-powered admin platform that turns Weekly Learning Hour (WLH) DOCX transcripts into structured 5-day micro-learning email plans, with Admin and PM dashboards.

## Features

- Upload WLH DOCX transcripts and run a multi-phase AI pipeline
- Generate topic plans, learning paths, and daily micro-learning emails
- Admin dashboard for transcript upload, pipeline runs, and email review
- PM dashboard for team-specific email customization and scheduling
- SMTP-based email delivery with weekday scheduling

## Tech stack

| Layer | Technology |
|-------|------------|
| Frontend | React 19, Vite, React Router |
| Backend | FastAPI, Uvicorn |
| AI / LLM | Groq API, Ollama (via agent-framework) |
| Database | SQLite |
| Auth | JWT with role-based Admin / PM access |

## Project structure

```text
.
├── frontend/          # React admin + PM UI
├── src/
│   ├── api/           # FastAPI routes and auth
│   └── wlh_agent/     # Agents, orchestration, scheduler
├── docs/              # Sample WLH transcript documents
├── requirements.txt   # Python dependencies
├── start.ps1          # One-command local startup (Windows)
├── .env.example       # Environment variable template
└── recipients.json.example
```

## Prerequisites

- Python 3.10+
- Node.js 18+
- Groq API key and/or local Ollama
- SMTP mailbox credentials for email delivery

## Quick start

### 1. Backend

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
copy recipients.json.example recipients.json
# Edit .env (GROQ_API_KEY, SMTP_*, etc.) and recipients.json
cd src
uvicorn api.main:app --reload --port 8000
```

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

**Default logins:** `admin` / `wlh2024` or `pm1` / `wlh2024`

### 3. One-command startup (Windows)

From the project root:

```powershell
.\start.ps1
```

## Environment setup

Copy `.env.example` to `.env` and configure:

- `GROQ_API_KEY` — Groq API key for LLM calls
- `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD` — outbound email
- `JWT_SECRET_KEY` — change before production use
- `SEED_PMS` — initial PM users (`username:password:team`)

Do not commit `.env`, `recipients.json`, local databases, or virtual environments.

## Documentation

- [WORKFLOW.md](WORKFLOW.md) — end-to-end workflows, AI agents, and app flow
- [ARCHITECTURE.md](ARCHITECTURE.md) — system architecture and file reference
- [data_flow_diagram.md](data_flow_diagram.md) — data flow overview

## License

Internal MAQ Software project. Contact the repository owner for usage terms.
