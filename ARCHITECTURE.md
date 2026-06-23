# WLH Micro-Learning — Architecture Guide

Phase-wise architecture, technology stack, code examples, and a file-by-file reference for the WLH Micro-Learning system.

---

## Table of Contents

1. [Technology Stack](#1-technology-stack)
2. [High-Level Architecture](#2-high-level-architecture)
3. [Phase 1 — Core Intelligence](#3-phase-1--core-intelligence)
4. [Phase 2 — Email Generation](#4-phase-2--email-generation)
5. [Phase 3 — Knowledge Enrichment](#5-phase-3--knowledge-enrichment)
6. [Phase 4 — API & Auth Layer](#6-phase-4--api--auth-layer)
7. [Phase 5 — Admin & PM Dashboards](#7-phase-5--admin--pm-dashboards)
8. [Phase 6 — Email Delivery & Scheduler](#6-phase-6--email-delivery--scheduler)
9. [Database Schema](#9-database-schema)
10. [File Reference — What Each File Does](#10-file-reference--what-each-file-does)

---

## 1. Technology Stack

| Layer | Technology | Purpose |
|-------|------------|---------|
| **Frontend** | React 19, Vite 8, React Router 7 | Admin + PM SPAs |
| **Backend API** | FastAPI, Uvicorn | REST + SSE pipeline streaming |
| **Auth** | python-jose (JWT), SHA-256 passwords | Role-based admin / pm access |
| **AI / LLM** | agent-framework, Groq API, Ollama | Topic extraction, planning, email writing |
| **Document parsing** | python-docx | WLH transcript extraction |
| **Web enrichment** | ddgs (DuckDuckGo), httpx, Jina Reader | GFG + MS Learn resource fetch |
| **Database** | SQLite | Users, sessions, emails, PM customizations |
| **Scheduling** | APScheduler | Weekday PM team email dispatch |
| **Email delivery** | pywin32 + Microsoft Outlook COM | Send from local Outlook account |
| **Config** | python-dotenv | `.env` driven settings |

---

## 2. High-Level Architecture

```mermaid
flowchart TB
    subgraph presentation [Presentation Layer]
        React[React Frontend]
        APIClient[frontend/src/api.js]
    end

    subgraph application [Application Layer - FastAPI]
        AuthR[src/api/auth.py]
        AdminR[src/api/routes/admin.py]
        PMR[src/api/routes/pm.py]
        EmailsR[src/api/routes/emails.py]
    end

    subgraph domain [Domain Layer - wlh_agent]
        Orch[orchestration/ phase1-3]
        Agents[agents/]
        Services[services/pm_email_service.py]
        Scheduler[scheduler/email_scheduler.py]
    end

    subgraph infrastructure [Infrastructure]
        LLM[core/llm_clients.py]
        Web[core/web_fetcher.py]
        Store[db/sqlite_store.py]
        JSON[core/storage.py]
        Outlook[src/send_email.py]
    end

    React --> APIClient --> application
    application --> domain
    domain --> infrastructure
    Scheduler --> Outlook
    AdminR --> Outlook
```

### Project directory layout

```
WLH_microlearning_share/
├── frontend/                 # React Admin + PM UI
├── src/
│   ├── api/                  # FastAPI app + routes
│   ├── wlh_agent/            # AI agents, workflows, DB
│   ├── send_email.py         # Outlook COM integration
│   └── main.py               # CLI pipeline entry (optional)
├── uploads/                  # Per-session DOCX uploads
├── output/                   # JSON pipeline artifacts
├── recipients.json           # Generic email recipient list
├── wlh_agent.db              # SQLite database
├── .env                      # Secrets and configuration
├── WORKFLOW.md               # Workflow diagrams
└── ARCHITECTURE.md           # This file
```

---

## 3. Phase 1 — Core Intelligence

**Goal:** Extract transcripts → topics → 5-day learning plan.

```mermaid
flowchart LR
    DOCX[DOCX files] --> TPA[TranscriptProcessingAgent]
    TPA --> TEA[TopicExtractionAgent]
    TEA --> LPA[LearningPlannerAgent]
    LPA --> Plan[micro_learning.json]
```

### Orchestration

**File:** `src/wlh_agent/orchestration/phase1_workflow.py`

```python
# Simplified flow
transcripts = self.transcript_agent.extract_from_folder(docs_dir)
extracted_topics = await self.topic_agent.extract_many(transcripts)
learning_plan = await self.planner_agent.generate(extracted_topics, focus_areas)
```

Admin pipeline passes `focus_areas=[]` (no focus at admin stage). CLI `src/main.py` can use interactive focus input.

### Agents

| File | Class | Responsibility |
|------|-------|----------------|
| `src/wlh_agent/agents/transcript_processing_agent.py` | `TranscriptProcessingAgent` | Parse DOCX paragraphs, extract speaker |
| `src/wlh_agent/agents/topic_extraction_agent.py` | `TopicExtractionAgent` | LLM extracts topics per transcript |
| `src/wlh_agent/agents/learning_planner_agent.py` | `LearningPlannerAgent` | LLM builds exactly 5 `daily_lessons` |

### LLM access pattern

**File:** `src/wlh_agent/agents/base.py` → `BaseAgent.run_prompt()`

**File:** `src/wlh_agent/core/llm_clients.py` → `LLMClientFactory`

```python
# Provider fallback from .env LLM_PROVIDER_ORDER (e.g. ollama,groq)
factory = LLMClientFactory(settings)
client = factory.create("groq")  # OpenAI-compatible client
```

### Artifacts written

**File:** `src/wlh_agent/core/storage.py` → `JsonArtifactStore.write()`

- `output/transcripts.json`
- `output/extracted_topics.json`
- `output/micro_learning.json`

---

## 4. Phase 2 — Email Generation

**Goal:** Turn enriched lessons into 5 micro-learning emails; persist to SQLite.

```mermaid
flowchart LR
    Enriched[enriched_learning_plan] --> EGA[EmailGenerationAgent]
    EGA --> JSON[generated_emails.json]
    EGA --> DB[(generated_emails table)]
```

### Orchestration

**File:** `src/wlh_agent/orchestration/phase2_workflow.py`

```python
session_id = session_id or str(uuid4())
generated_emails = await self.email_agent.generate_many(lessons)
self.sqlite_store.save_generated_emails(session_id, generated_emails)
```

### Agent

**File:** `src/wlh_agent/agents/email_generation_agent.py`

- Builds structured JSON prompt with `deep_content`, `web_context`, `real_resources`
- Returns `{ day, title, subject, email_content }`

### Data contracts

**File:** `src/wlh_agent/schemas.py`

```python
class GeneratedEmail(TypedDict, total=False):
    session_id: str
    day: int
    title: str
    subject: str
    email_content: str
```

---

## 5. Phase 3 — Knowledge Enrichment

**Goal:** Enrich each lesson with transcript depth + GFG/MS Learn web content.

```mermaid
flowchart TD
    Plan[daily_lessons] --> WF[web_fetcher.py]
    WF --> GFG[GFG articles]
    WF --> MS[MS Learn pages]
    GFG --> KEA[KnowledgeEnrichmentAgent]
    MS --> KEA
    Transcript[raw_transcript] --> KEA
    KEA --> Enriched[enriched_learning_plan.json]
```

### Orchestration

**File:** `src/wlh_agent/orchestration/phase3_workflow.py`

Runs **before** Phase 2 in the admin pipeline (Phase 1 → 3 → 2).

### Web fetcher

**File:** `src/wlh_agent/core/web_fetcher.py`

```python
# Keyword-based DDGS search (avoids long quoted queries that return zero results)
gfg = await fetch_gfg_resources(lesson_title, main_topic)
ms = await fetch_ms_learn_resources(lesson_title, main_topic)
# Jina Reader fetches page excerpts: https://r.jina.ai/{url}
```

### Enrichment agent

**File:** `src/wlh_agent/agents/knowledge_enrichment_agent.py`

- LLM produces `deep_content` + `web_context`
- Fallback: `_build_web_context_fallback()` synthesizes web_context from fetched excerpts if LLM returns empty

### Session context persistence (for PM regeneration)

**File:** `src/wlh_agent/db/sqlite_store.py` → `save_session_context()`

Called after pipeline in `src/api/routes/admin.py` — stores enriched plan + transcript for PM AI regenerate without re-running pipeline.

---

## 6. Phase 4 — API & Auth Layer

```mermaid
flowchart TB
    Main[src/api/main.py] --> Lifespan[seed_users + start_scheduler]
    Main --> Routers[Route modules]
    Routers --> Auth[src/api/routes/auth.py]
    Routers --> Admin[src/api/routes/admin.py]
    Routers --> PM[src/api/routes/pm.py]
    Routers --> Emails[src/api/routes/emails.py]
    Auth --> JWT[src/api/auth.py]
    Admin --> SQLite
    PM --> PMService[pm_email_service.py]
    PM --> SQLite
```

### App entry

**File:** `src/api/main.py`

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    seed_users()           # src/api/auth.py
    start_scheduler(settings)  # src/wlh_agent/scheduler/email_scheduler.py
    yield
    stop_scheduler()

app.include_router(admin_router)  # prefix /api/admin
app.include_router(pm_router)       # prefix /api/pm
```

### Auth

**File:** `src/api/auth.py`

```python
def create_access_token(user: dict) -> str:
    payload = {
        "sub": user["username"],
        "role": user["role"],       # "admin" | "pm"
        "user_id": user["id"],
        "team_name": user.get("team_name", ""),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

require_admin = require_role("admin")
require_pm = require_role("pm")
```

### Key API routes

| Prefix | File | Endpoints |
|--------|------|-----------|
| `/api/auth` | `src/api/routes/auth.py` | login, me |
| `/api/admin` | `src/api/routes/admin.py` | upload, pipeline SSE, submit-review, pms, send-generic |
| `/api/pm` | `src/api/routes/pm.py` | reviews, team-emails CRUD, regenerate, approve, team-members |
| `/api/emails` | `src/api/routes/emails.py` | list/view generic emails |
| `/api/sessions` | `src/api/routes/sessions.py` | session history |

### Configuration

**File:** `src/wlh_agent/config.py` → `load_settings()`

Reads from `.env`: LLM keys, paths, scheduler hour/timezone, uploads dir.

---

## 7. Phase 5 — Admin & PM Dashboards

```mermaid
flowchart TB
    subgraph admin [Admin Routes - App.jsx]
        AD[AdminDashboard]
        UP[TranscriptUpload]
        AP[AdminPipeline]
        AE[AdminEmails]
        AS[AdminSendGeneric]
        MP[ManagePMs]
    end

    subgraph pm [PM Routes - App.jsx]
        PD[PMDashboard]
        PR[PMReviews]
        PE[PMEmailEditor]
        PT[PMTeamMembers]
    end

    Login[Login.jsx] -->|role admin| admin
    Login -->|role pm| pm
```

### Frontend routing

**File:** `frontend/src/App.jsx`

- `AdminLayout` — guards `wlh_role === 'admin'`
- `PMLayout` — guards `wlh_role === 'pm'`

### API client

**File:** `frontend/src/api.js`

Central `fetch` wrapper with JWT Bearer token; functions for every backend endpoint.

### Sidebars

| File | Role |
|------|------|
| `frontend/src/components/AdminSidebar.jsx` | Admin navigation |
| `frontend/src/components/PMSidebar.jsx` | PM navigation |

---

## 8. Phase 6 — Email Delivery & Scheduler

```mermaid
sequenceDiagram
    participant Sched as email_scheduler.py
    participant DB as sqlite_store.py
    participant Outlook as send_email.py
    participant User as Recipient inbox

    Sched->>DB: get_approved_team_emails_for_day(today)
    Sched->>DB: list_team_members(pm_user_id)
    loop each team member
        Sched->>Outlook: send_email_via_outlook(team_email, [email])
        Outlook->>User: Email from your Outlook account
        Sched->>DB: log_send + mark_pm_team_email_sent
    end
```

### Outlook integration

**File:** `src/send_email.py`

```python
def send_email_via_outlook(email_data: dict, recipients: list[str]) -> None:
    outlook = win32com.client.Dispatch("Outlook.Application")
    mail = outlook.CreateItem(0)
    mail.To = ";".join(recipients)
    mail.Subject = email_data.get("subject", ...)
    mail.Body = email_data.get("email_content", "")
    mail.Send()  # Sends from signed-in Outlook profile on this machine
```

### PM email customization service

**File:** `src/wlh_agent/services/pm_email_service.py`

```python
async def regenerate_day(session_id, day, pm_user_id, focus_area):
    ctx = store.get_session_context(session_id)
    lesson = enriched_plan lesson for day
    # Main topic primary, focus area secondary
    generated = await self._generate_with_focus(
        lesson, raw_transcript, focus_area, ...
    )
    return store.upsert_pm_team_email(...)
```

---

## 9. Database Schema

**File:** `src/wlh_agent/db/sqlite_store.py` → `initialize()`

```mermaid
erDiagram
    users ||--o{ team_members : has
    users ||--o{ pm_team_emails : owns
    sessions ||--o{ generated_emails : contains
    sessions ||--|| session_context : has
    pm_team_emails ||--o{ send_log : logged

    users {
        int id PK
        string username
        string role
        string team_name
    }
    sessions {
        string session_id PK
        string status
        string docs_path
    }
    generated_emails {
        int id PK
        string session_id
        int day
        string subject
        string email_content
    }
    session_context {
        string session_id PK
        text enriched_plan_json
        text raw_transcript
    }
    team_members {
        int id PK
        int pm_user_id FK
        string name
        string email
    }
    pm_team_emails {
        int id PK
        string session_id
        int day
        int pm_user_id FK
        string status
        text email_content
    }
    send_log {
        int id PK
        string recipient_email
        string send_type
    }
```

---

## 10. File Reference — What Each File Does

### Root

| File | Purpose |
|------|---------|
| `recipients.json` | Email addresses for **generic** admin sends |
| `.env` / `.env.example` | API keys, auth, scheduler, paths |
| `requirements.txt` | Python dependencies |
| `WORKFLOW.md` | Workflow diagrams (this project's user guide) |
| `ARCHITECTURE.md` | Architecture documentation (this file) |

### `src/` — Backend entry

| File | Purpose |
|------|---------|
| `src/main.py` | CLI: run full pipeline without UI (`python src/main.py`) |
| `src/send_email.py` | Outlook COM send + `load_recipients()` |

### `src/api/` — FastAPI application

| File | Purpose |
|------|---------|
| `src/api/main.py` | FastAPI app, CORS, router registration, scheduler lifespan |
| `src/api/auth.py` | JWT, password hash, user seeding, `require_admin` / `require_pm` |
| `src/api/routes/auth.py` | `POST /api/auth/login`, `GET /api/auth/me` |
| `src/api/routes/admin.py` | Upload, pipeline SSE, submit-review, PM CRUD, generic send |
| `src/api/routes/pm.py` | PM reviews, team email edit/regenerate/approve, team members |
| `src/api/routes/emails.py` | List/view generic emails (admin + pm read) |
| `src/api/routes/sessions.py` | List pipeline sessions |
| `src/api/routes/pipeline.py` | Legacy pipeline route (superseded by admin route) |

### `src/wlh_agent/` — AI domain

| File | Purpose |
|------|---------|
| `src/wlh_agent/config.py` | Load `.env` into `Settings` dataclass |
| `src/wlh_agent/schemas.py` | TypedDict contracts for pipeline data |
| `src/wlh_agent/agents/base.py` | `BaseAgent` — LLM prompt runner with provider fallback |
| `src/wlh_agent/agents/transcript_processing_agent.py` | DOCX → transcript text |
| `src/wlh_agent/agents/topic_extraction_agent.py` | Transcript → topics JSON |
| `src/wlh_agent/agents/learning_planner_agent.py` | Topics → 5-day plan |
| `src/wlh_agent/agents/knowledge_enrichment_agent.py` | Lesson + web → deep_content, web_context |
| `src/wlh_agent/agents/email_generation_agent.py` | Lesson → email JSON |
| `src/wlh_agent/orchestration/phase1_workflow.py` | Orchestrates Phase 1 agents |
| `src/wlh_agent/orchestration/phase2_workflow.py` | Email generation + SQLite save |
| `src/wlh_agent/orchestration/phase3_workflow.py` | Knowledge enrichment orchestration |
| `src/wlh_agent/core/llm_clients.py` | Groq / Ollama OpenAI-compatible clients |
| `src/wlh_agent/core/json_parser.py` | Robust LLM JSON extraction |
| `src/wlh_agent/core/web_fetcher.py` | DDGS + Jina GFG/MS Learn fetch |
| `src/wlh_agent/core/storage.py` | Write JSON artifacts to `output/` |
| `src/wlh_agent/core/events.py` | Workflow event logging hooks |
| `src/wlh_agent/core/observability.py` | Logging configuration |
| `src/wlh_agent/db/sqlite_store.py` | All SQLite tables and repository methods |
| `src/wlh_agent/services/pm_email_service.py` | PM manual save + AI regeneration logic |
| `src/wlh_agent/scheduler/email_scheduler.py` | APScheduler weekday PM team send job |

### `frontend/` — React UI

| File | Purpose |
|------|---------|
| `frontend/src/main.jsx` | React DOM mount |
| `frontend/src/App.jsx` | Routes, AdminLayout, PMLayout guards |
| `frontend/src/api.js` | All backend API calls + JWT handling |
| `frontend/src/index.css` | Global styles |
| `frontend/vite.config.js` | Dev server + `/api` proxy to :8000 |
| `frontend/src/pages/Login.jsx` | Login form, role-based redirect |
| `frontend/src/components/AdminSidebar.jsx` | Admin nav |
| `frontend/src/components/PMSidebar.jsx` | PM nav |
| `frontend/src/pages/admin/AdminDashboard.jsx` | Admin home, session list |
| `frontend/src/pages/admin/TranscriptUpload.jsx` | DOCX upload |
| `frontend/src/pages/admin/AdminPipeline.jsx` | Run pipeline with SSE logs |
| `frontend/src/pages/admin/AdminEmails.jsx` | Email list + submit for review |
| `frontend/src/pages/admin/AdminEmailViewer.jsx` | Full generic email preview |
| `frontend/src/pages/admin/AdminSendGeneric.jsx` | Manual generic send |
| `frontend/src/pages/admin/ManagePMs.jsx` | Create PM accounts |
| `frontend/src/pages/pm/PMDashboard.jsx` | PM home + review summary |
| `frontend/src/pages/pm/PMReviews.jsx` | Review queue |
| `frontend/src/pages/pm/PMReviewSession.jsx` | 5-day status overview |
| `frontend/src/pages/pm/PMEmailEditor.jsx` | Edit, preview, regenerate, approve |
| `frontend/src/pages/pm/PMTeamMembers.jsx` | Team roster management |

### Legacy frontend (not wired in App.jsx)

| File | Purpose |
|------|---------|
| `frontend/src/pages/Dashboard.jsx` | Old single-dashboard home |
| `frontend/src/pages/PipelineRunner.jsx` | Old pipeline UI with focus areas |
| `frontend/src/pages/EmailList.jsx` | Old email list |
| `frontend/src/pages/EmailViewer.jsx` | Old email viewer |
| `frontend/src/pages/SendEmail.jsx` | Old send page |
| `frontend/src/components/Sidebar.jsx` | Old sidebar |

---

## Architectural Patterns Used

| Pattern | Where | Example |
|---------|-------|---------|
| **Agent pattern** | `src/wlh_agent/agents/` | One agent per AI task |
| **Workflow orchestration** | `src/wlh_agent/orchestration/` | Multi-agent pipelines |
| **Repository pattern** | `src/wlh_agent/db/sqlite_store.py` | All DB access centralized |
| **Service layer** | `src/wlh_agent/services/pm_email_service.py` | PM business logic separate from routes |
| **JWT role-based access** | `src/api/auth.py` | `require_admin`, `require_pm` |
| **SSE streaming** | `src/api/routes/admin.py` | Pipeline progress to UI |
| **Scheduled jobs** | `src/wlh_agent/scheduler/` | APScheduler cron on weekdays |
| **OpenAI-compatible LLM abstraction** | `src/wlh_agent/core/llm_clients.py` | Swap Groq / Ollama via `.env` |

---

## Pipeline Execution Order (Admin API)

```mermaid
sequenceDiagram
    participant AdminAPI as admin.py run_session_pipeline
    participant P1 as phase1_workflow.py
    participant P3 as phase3_workflow.py
    participant P2 as phase2_workflow.py
    participant DB as sqlite_store.py

    AdminAPI->>P1: run(docs_dir=uploads/session_id)
    P1-->>AdminAPI: learning_plan + raw_transcript
    AdminAPI->>P3: run(learning_plan, transcript)
    P3-->>AdminAPI: enriched_plan
    AdminAPI->>P2: run(enriched_plan, session_id)
    P2-->>AdminAPI: generated_emails
    AdminAPI->>DB: save_session_context + ensure_session_record
```

**Code location:** `src/api/routes/admin.py` → `run_session_pipeline()` → `event_stream()`

---

## Environment Variables Reference

| Variable | File reading it | Purpose |
|----------|-----------------|---------|
| `GROQ_API_KEY` | `config.py` | Groq LLM API |
| `LLM_PROVIDER_ORDER` | `config.py` | e.g. `ollama,groq` |
| `DATABASE_FILE` | `config.py` | SQLite path |
| `UPLOADS_DIR` | `config.py` | Transcript upload folder |
| `OUTPUT_DIR` | `config.py` | JSON artifacts |
| `ADMIN_USERNAME/PASSWORD` | `auth.py` | Admin seed |
| `SEED_PMS` | `auth.py` | PM account seed |
| `SCHEDULER_SEND_HOUR` | `config.py`, `email_scheduler.py` | Weekday send hour |
| `SCHEDULER_TIMEZONE` | `config.py`, `email_scheduler.py` | e.g. Asia/Kolkata |

See `.env.example` for full list.
