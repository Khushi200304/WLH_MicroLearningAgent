# WLH Micro-Learning Agent

AI-powered admin platform that turns Weekly Learning Hour (WLH) DOCX transcripts into structured 3–5 day micro-learning email plans.

## Features

- Upload WLH DOCX transcripts and run a multi-phase AI pipeline
- Generate topic plans, 3–5 day learning paths, and daily micro-learning emails with MCQ quizzes
- Admin dashboard for transcript upload, pipeline runs, email review, and preview
- Send emails immediately or schedule weekday delivery via SMTP
- Web enrichment for verified reading links (GeeksforGeeks, Microsoft Learn)

## Tech stack

| Layer | Technology |
|-------|------------|
| Frontend | React 19, Vite 8, React Router 7 |
| Backend | FastAPI, Uvicorn |
| AI / LLM | Groq API, Ollama (via agent-framework) |
| Database | SQLite |
| Scheduling | APScheduler |
| Email | SMTP (Gmail / Microsoft 365) |
| Auth | JWT (admin-only) |

## Project structure

```text
.
├── frontend/          # React admin UI
├── src/
│   ├── api/           # FastAPI routes and auth
│   ├── send_email.py  # HTML email builder + SMTP delivery
│   └── wlh_agent/     # Agents, orchestration, scheduler
├── docs/              # Platform docs and sample WLH transcripts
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

By default, `.env.example` tries **Ollama first**, then Groq (`LLM_PROVIDER_ORDER=ollama,groq`). If you only use Groq, set `LLM_PROVIDER_ORDER=groq`.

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

**Default login:** `admin` / `wlh2024`

### 3. One-command startup (Windows)

From the project root:

```powershell
.\start.ps1
```

## Environment setup

Copy `.env.example` to `.env` and configure:

- `GROQ_API_KEY` — Groq API key for LLM calls
- `LLM_PROVIDER_ORDER` — provider fallback order (default: `ollama,groq`)
- `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD` — outbound email
- `JWT_SECRET_KEY` — change before production use
- `MIN_LEARNING_DAYS` / `MAX_LEARNING_DAYS` — email track length (default 3–5 days)

Do not commit `.env`, `recipients.json`, local databases, or virtual environments.

## Documentation

- [docs/PLATFORM_DOCUMENT.md](docs/PLATFORM_DOCUMENT.md) — product overview and current admin-only workflows
- [WORKFLOW.md](WORKFLOW.md) — detailed workflow guide (some sections reference older PM/Outlook behavior)
- [ARCHITECTURE.md](ARCHITECTURE.md) — system architecture and file reference (email delivery section is outdated)
- [data_flow_diagram.md](data_flow_diagram.md) — data flow overview

## License

Internal MAQ Software project. Contact the repository owner for usage terms.
