# WLH Micro-Learning Frontend — Complete Workflow Guide

End-to-end workflows for **`WLH_microlearning_frontend`**: from WLH transcript upload through AI pipeline, React dashboards, PM customization, and Outlook delivery.

For plain-language context handling, see a companion guide (create `HOW_IT_WORKS.md` if needed). For file-level architecture, see [ARCHITECTURE.md](./ARCHITECTURE.md).

---

## Table of contents

1. [Master workflow — start here](#1-master-workflow--start-here)
2. [System architecture](#2-system-architecture)
3. [Frontend UI map](#3-frontend-ui-map)
4. [Authentication](#4-authentication)
5. [Admin workflow](#5-admin-workflow)
6. [AI agents — how they work](#6-ai-agents--how-they-work)
7. [AI pipeline (Phase 1 → 3 → 2)](#7-ai-pipeline-phase-1--3--2)
8. [Session lifecycle](#8-session-lifecycle)
9. [PM workflow](#9-pm-workflow)
10. [Email delivery](#10-email-delivery)
11. [Data and storage](#11-data-and-storage)
12. [How to run](#12-how-to-run)

> **Diagram note:** All Mermaid charts use dark connector lines (`#0f172a`) on light backgrounds so arrows remain visible in Cursor, GitHub, and VS Code preview.

---

## 1. Master workflow — start here

This is the **full story** from opening the app to emails in inboxes.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'secondaryColor': '#dcfce7', 'secondaryTextColor': '#0f172a', 'secondaryBorderColor': '#166534', 'tertiaryColor': '#ede9fe', 'tertiaryTextColor': '#0f172a', 'tertiaryBorderColor': '#5b21b6', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff', 'nodeTextColor': '#0f172a', 'mainBkg': '#ffffff'}}}%%
flowchart TB
    START(["🟠 START<br/>Open http://localhost:5173"])

    START --> LOGIN{"Who logs in?"}

    LOGIN -->|"Admin"| ADM_FLOW
    LOGIN -->|"PM"| PM_FLOW

    subgraph ADM_FLOW["① ADMIN — Build generic content"]
        direction TB
        A1["📄 Upload WLH DOCX<br/><i>/admin/upload</i>"]
        A2["⚙️ Run AI Pipeline<br/><i>/admin/pipeline</i>"]
        A3["👀 Preview 5 emails<br/><i>/admin/emails</i>"]
        A4["📤 Submit for PM review"]
        A5["📧 Send generic (optional)<br/><i>/admin/send</i>"]
        A1 --> A2 --> A3 --> A4
        A3 --> A5
    end

    subgraph AI_PIPE["② SYSTEM — AI pipeline (automatic)"]
        direction LR
        P1["Phase 1<br/>Parse + Plan"]
        P3["Phase 3<br/>Enrich + Web"]
        P2["Phase 2<br/>Write emails"]
        P1 --> P3 --> P2
    end

    A2 --> AI_PIPE
    AI_PIPE --> A3

    subgraph PM_FLOW["③ PM — Customize for team"]
        direction TB
        M1["📋 Open review queue<br/><i>/pm/reviews</i>"]
        M2["✏️ Edit or Regenerate AI<br/><i>/pm/reviews/…/day</i>"]
        M3["👥 Add team members<br/><i>/pm/team</i>"]
        M4["✅ Approve day"]
        M1 --> M2 --> M3 --> M4
    end

    A4 --> M1

    subgraph SEND_GEN["④a GENERIC send — Admin manual"]
        direction TB
        G1["Load recipients.json"]
        G2["Exclude PM team rosters"]
        G3["Outlook → generic inboxes"]
        G1 --> G2 --> G3
    end

    A5 --> G1

    subgraph SEND_TEAM["④b TEAM send — Scheduler automatic"]
        direction TB
        S1["Mon–Fri at SCHEDULER_SEND_HOUR"]
        S2["Weekday → Day 1…5"]
        S3["Outlook → team_members"]
        S1 --> S2 --> S3
    end

    M4 --> S1

    classDef start fill:#fff7ed,stroke:#ea580c,stroke-width:3px,color:#9a3412
    classDef admin fill:#eff6ff,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef pipeline fill:#f5f3ff,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
    classDef pm fill:#f0fdf4,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef generic fill:#dbeafe,stroke:#1d4ed8,stroke-width:2px,color:#1e3a8a
    classDef team fill:#dcfce7,stroke:#15803d,stroke-width:2px,color:#14532d

    class START start
    class A1,A2,A3,A4,A5 admin
    class P1,P3,P2 pipeline
    class M1,M2,M3,M4 pm
    class G1,G2,G3 generic
    class S1,S2,S3 team

    linkStyle default stroke:#0f172a,stroke-width:2px
```

### Step summary

| Step | Role | What happens |
|:----:|------|--------------|
| **①** | Admin | Upload transcript → run pipeline → preview emails → submit for PM review |
| **②** | System | AI builds 5-day plan → enriches with GFG/MS Learn → writes 5 generic emails |
| **③** | PM | Customize per day → add team roster → approve for weekday auto-send |
| **④a** | Admin | Manually sends **generic** emails to `recipients.json` (team roster excluded) |
| **④b** | Scheduler | Automatically sends **PM team** emails Mon–Fri via Outlook |

**Phase order:** `1 → 3 → 2` (enrichment runs **before** email writing).

---

## 2. System architecture

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'secondaryColor': '#dcfce7', 'secondaryTextColor': '#0f172a', 'secondaryBorderColor': '#166534', 'tertiaryColor': '#ede9fe', 'tertiaryTextColor': '#0f172a', 'tertiaryBorderColor': '#5b21b6', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff', 'nodeTextColor': '#0f172a', 'mainBkg': '#ffffff'}}}%%
flowchart TB
    subgraph USERS["👤 Users"]
        ADMIN["Admin"]
        PM["PM Team Lead"]
        TEAM["Team Member"]
        GENERIC["Generic Recipient"]
    end

    subgraph FE["🖥️ React Frontend — port 5173"]
        direction TB
        LOGIN_UI["Login.jsx"]
        ADMIN_UI["Admin pages<br/>Dashboard · Upload · Pipeline · Emails · Send"]
        PM_UI["PM pages<br/>Dashboard · Reviews · Editor · Team"]
        API_JS["api.js — JWT client"]
    end

    subgraph BE["⚙️ FastAPI Backend — port 8000"]
        direction TB
        AUTH_R["auth.py"]
        ADMIN_R["routes/admin.py"]
        PM_R["routes/pm.py"]
        EMAILS_R["routes/emails.py"]
        PIPE["Phase 1 → 3 → 2"]
        SCHED["APScheduler"]
        OUTLOOK["send_email.py<br/>Outlook COM + HTML"]
    end

    subgraph STORE["💾 Storage"]
        DB[("SQLite<br/>wlh_agent.db")]
        UP["uploads/{session_id}/"]
        OUT["output/*.json"]
        REC["recipients.json"]
    end

    subgraph EXT["🌐 External"]
        GROQ["Groq / Ollama LLM"]
        DDGS["DuckDuckGo Search"]
        JINA["Jina Reader"]
        OL["Outlook Desktop"]
    end

    ADMIN --> LOGIN_UI
    PM --> LOGIN_UI
    LOGIN_UI --> API_JS
    ADMIN --> ADMIN_UI --> API_JS
    PM --> PM_UI --> API_JS

    API_JS --> AUTH_R & ADMIN_R & PM_R & EMAILS_R
    ADMIN_R --> PIPE
    PIPE --> GROQ & DDGS & JINA
    PIPE --> DB & UP & OUT
    PM_R --> DB
    SCHED --> OUTLOOK
    ADMIN_R --> OUTLOOK
    OUTLOOK --> OL
    OL --> TEAM & GENERIC
    OUTLOOK --> REC
    OUTLOOK --> DB

    classDef fe fill:#eff6ff,stroke:#2563eb,stroke-width:2px
    classDef be fill:#f5f3ff,stroke:#7c3aed,stroke-width:2px
    classDef store fill:#f8fafc,stroke:#64748b,stroke-width:2px
    classDef ext fill:#fff7ed,stroke:#ea580c,stroke-width:2px

    class LOGIN_UI,ADMIN_UI,PM_UI,API_JS fe
    class AUTH_R,ADMIN_R,PM_R,EMAILS_R,PIPE,SCHED,OUTLOOK be
    class DB,UP,OUT,REC store
    class GROQ,DDGS,JINA,OL ext
```

| Layer | Technology | Port |
|-------|------------|------|
| Frontend | React 19 + Vite + React Router | **5173** |
| Backend | FastAPI + Uvicorn | **8000** |
| Database | SQLite | `wlh_agent.db` |
| Email | pywin32 + Outlook COM | Local Windows |
| LLM | Groq API and/or Ollama | `.env` driven |

---

## 3. Frontend UI map

All screens live under `frontend/src/`. Routes are defined in `App.jsx`.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'secondaryColor': '#dcfce7', 'secondaryTextColor': '#0f172a', 'secondaryBorderColor': '#166534', 'tertiaryColor': '#ede9fe', 'tertiaryTextColor': '#0f172a', 'tertiaryBorderColor': '#5b21b6', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff', 'nodeTextColor': '#0f172a', 'mainBkg': '#ffffff'}}}%%
flowchart LR
    ROOT(["/"]) --> LOGIN["/login<br/>Login.jsx"]

    LOGIN -->|"admin JWT"| ADM
    LOGIN -->|"pm JWT"| PMR

    subgraph ADM["🔵 Admin shell — AdminSidebar"]
        direction TB
        D1["/admin/dashboard<br/>AdminDashboard"]
        D2["/admin/upload<br/>TranscriptUpload"]
        D3["/admin/pipeline<br/>AdminPipeline"]
        D4["/admin/emails<br/>AdminEmails"]
        D5["/admin/emails/:id/:day<br/>AdminEmailViewer"]
        D6["/admin/send<br/>AdminSendGeneric"]
        D7["/admin/pms<br/>ManagePMs"]
    end

    subgraph PMR["🟢 PM shell — PMSidebar"]
        direction TB
        P1["/pm/dashboard<br/>PMDashboard"]
        P2["/pm/reviews<br/>PMReviews"]
        P3["/pm/reviews/:id<br/>PMReviewSession"]
        P4["/pm/reviews/:id/:day<br/>PMEmailEditor"]
        P5["/pm/team<br/>PMTeamMembers"]
    end

    classDef admin fill:#eff6ff,stroke:#2563eb,stroke-width:2px
    classDef pm fill:#f0fdf4,stroke:#16a34a,stroke-width:2px
    classDef shared fill:#fff7ed,stroke:#ea580c,stroke-width:2px

    class D1,D2,D3,D4,D5,D6,D7 admin
    class P1,P2,P3,P4,P5 pm
    class LOGIN,ROOT shared
```

### Typical user journeys

| Persona | Path through the UI |
|---------|---------------------|
| **Admin (first time)** | Login → Upload → Pipeline → Emails → Submit review |
| **Admin (send blast)** | Login → Send Generic → pick session + day → confirm |
| **PM (review batch)** | Login → Reviews → pick session → 5-day overview → edit each day |
| **PM (go live)** | Team Members (add emails) → Email Editor → Approve each day |

---

## 4. Authentication

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'actorBorder': '#334155', 'actorBkg': '#f1f5f9', 'actorTextColor': '#0f172a', 'signalColor': '#0f172a', 'signalTextColor': '#0f172a', 'labelBoxBkgColor': '#dbeafe', 'labelBoxBorderColor': '#1e40af', 'labelTextColor': '#0f172a', 'loopTextColor': '#0f172a', 'noteBorderColor': '#475569', 'noteBkgColor': '#fef9c3'}}}%%
sequenceDiagram
    autonumber
    actor User
    participant UI as Login.jsx
    participant API as api.js
    participant Auth as routes/auth.py
    participant DB as sqlite_store.py

    User->>UI: Enter username + password
    UI->>API: login(username, password)
    API->>Auth: POST /api/auth/login
    Auth->>DB: get_user_by_username()
    DB-->>Auth: user row (role, team_name, password hash)
    Auth->>Auth: verify password + issue JWT
    Auth-->>API: { token, role, team_name }
    API-->>UI: Store wlh_token + wlh_role in localStorage

    alt role = admin
        UI->>User: Navigate /admin/dashboard
    else role = pm
        UI->>User: Navigate /pm/dashboard
    end
```

| Item | Source |
|------|--------|
| Admin credentials | `.env` → `ADMIN_USERNAME`, `ADMIN_PASSWORD` |
| PM accounts | `.env` → `SEED_PMS` (e.g. `pm1:wlh2024:Team Alpha`) |
| JWT secret | `.env` → `JWT_SECRET_KEY` |
| Route guards | `App.jsx` → `AdminLayout` / `PMLayout` |

Default logins: **`admin` / `wlh2024`** · **`pm1` / `wlh2024`** · **`pm2` / `wlh2024`**

---

## 5. Admin workflow

### 5.1 High-level steps

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff'}}}%%
flowchart LR
    U["📄 Upload DOCX"] --> R["⚙️ Run Pipeline"]
    R --> P["👀 Preview 5 emails"]
    P --> S["📤 Submit for PM review"]
    S --> V["PMs see batch in queue"]
    P --> G["📧 Send generic (optional)"]

    style U fill:#eff6ff,stroke:#2563eb,stroke-width:2px
    style R fill:#f5f3ff,stroke:#7c3aed,stroke-width:2px
    style P fill:#eff6ff,stroke:#2563eb,stroke-width:2px
    style S fill:#eff6ff,stroke:#2563eb,stroke-width:2px
    style V fill:#f0fdf4,stroke:#16a34a,stroke-width:2px
    style G fill:#dbeafe,stroke:#1d4ed8,stroke-width:2px
```

### 5.2 Detailed sequence

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'actorBorder': '#334155', 'actorBkg': '#f1f5f9', 'actorTextColor': '#0f172a', 'signalColor': '#0f172a', 'signalTextColor': '#0f172a', 'labelBoxBkgColor': '#dbeafe', 'labelBoxBorderColor': '#1e40af', 'labelTextColor': '#0f172a', 'loopTextColor': '#0f172a', 'noteBorderColor': '#475569', 'noteBkgColor': '#fef9c3'}}}%%
sequenceDiagram
    autonumber
    actor Admin
    participant Upload as TranscriptUpload.jsx
    participant Pipe as AdminPipeline.jsx
    participant Emails as AdminEmails.jsx
    participant API as routes/admin.py
    participant Store as sqlite_store.py
    participant Disk as uploads/

    Admin->>Upload: Select .docx files
    Upload->>API: POST /api/admin/transcripts/upload
    API->>Store: create_session(status=uploaded)
    API->>Disk: Save files to uploads/{session_id}/
    API-->>Upload: session_id

    Admin->>Pipe: Run Pipeline
    Pipe->>API: POST /api/admin/sessions/{id}/run-pipeline (SSE stream)
    API->>API: Phase 1 → Phase 3 → Phase 2
    API->>Store: save_generated_emails + save_session_context
    API-->>Pipe: Live log events (progress bar)

    Admin->>Emails: Preview Day 1–5
    Emails->>API: GET /api/emails?session_id=
    API-->>Emails: 5 generic emails

    Admin->>API: POST /api/admin/sessions/{id}/submit-review
    API->>Store: sessions.status = in_review
    API-->>Admin: PM dashboards now show this batch
```

### 5.3 Admin action reference

| Action | UI page | API endpoint | Backend |
|--------|---------|--------------|---------|
| View sessions | `AdminDashboard.jsx` | `GET /api/admin/sessions` | `admin.py` |
| Upload transcripts | `TranscriptUpload.jsx` | `POST /api/admin/transcripts/upload` | `admin.py` |
| Run pipeline | `AdminPipeline.jsx` | `POST /api/admin/sessions/{id}/run-pipeline` | `admin.py` (SSE) |
| List emails | `AdminEmails.jsx` | `GET /api/emails?session_id=` | `emails.py` |
| View one email | `AdminEmailViewer.jsx` | `GET /api/emails/{session}/{day}` | `emails.py` |
| Submit for review | `AdminEmails.jsx` | `POST /api/admin/sessions/{id}/submit-review` | `admin.py` |
| Manage PMs | `ManagePMs.jsx` | `GET/POST /api/admin/pms` | `admin.py` |
| Send generic | `AdminSendGeneric.jsx` | `POST /api/admin/emails/send-generic` | `admin.py` |

---

## 6. AI agents — how they work

The system has **5 specialized agents** in `src/wlh_agent/agents/`, plus **web scraping** (`web_fetcher.py`) and **PM regeneration** (`pm_email_service.py`). Four agents extend `BaseAgent` and call Groq/Ollama via `agent-framework`.

### 6.0 Agent orchestration map

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#ffffff', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#334155', 'clusterBkg': '#f8fafc', 'clusterBorder': '#0f172a'}}}%%
flowchart TB
    DOCX["DOCX uploads"] --> A1

    subgraph P1["Phase 1 — Parse and Plan"]
        A1["TranscriptProcessingAgent<br/><i>no LLM</i>"]
        A2["TopicExtractionAgent<br/><i>LLM × N talks</i>"]
        A3["LearningPlannerAgent<br/><i>LLM × 1</i>"]
        A1 --> A2 --> A3
    end

    A3 --> PLAN["5-day plan + raw_transcript"]

    subgraph P3["Phase 3 — Enrich"]
        WEB["web_fetcher.py<br/>DDGS + Jina"]
        A4["KnowledgeEnrichmentAgent<br/><i>LLM × 5 days</i>"]
        PLAN --> WEB
        PLAN --> A4
        WEB --> A4
    end

    A4 --> ENR["deep_content + web_context"]

    subgraph P2["Phase 2 — Write emails"]
        A5["EmailGenerationAgent<br/><i>LLM × 5 days</i>"]
        ENR --> A5
    end

    A5 --> GEN["5 generic emails"]

    subgraph PMREGEN["PM Regenerate — optional"]
        A3B["LearningPlannerAgent<br/><i>only if focus set</i>"]
        A4B["KnowledgeEnrichmentAgent<br/><i>only if focus set</i>"]
        A5B["EmailGenerationAgent or<br/>pm_email_service prompt"]
        GEN --> PMREGEN
        A3B --> A4B --> A5B
    end

    classDef noLlm fill:#f1f5f9,stroke:#475569,stroke-width:2px,color:#0f172a
    classDef llm fill:#ede9fe,stroke:#5b21b6,stroke-width:2px,color:#0f172a
    classDef infra fill:#fef3c7,stroke:#b45309,stroke-width:2px,color:#0f172a
    classDef output fill:#dcfce7,stroke:#166534,stroke-width:2px,color:#0f172a

    class A1 noLlm
    class A2,A3,A4,A5,A3B,A4B,A5B llm
    class WEB infra
    class PLAN,ENR,GEN output

    linkStyle default stroke:#0f172a,stroke-width:2px
```

### Agent reference table

| # | Agent | File | Uses LLM? | When it runs | Input | Output |
|---|-------|------|-----------|--------------|-------|--------|
| 1 | **TranscriptProcessingAgent** | `transcript_processing_agent.py` | No | Phase 1, per DOCX | `.docx` paragraphs | `transcript`, `speaker_name`, `file_name` |
| 2 | **TopicExtractionAgent** | `topic_extraction_agent.py` | Yes | Phase 1, per talk | Transcript (trimmed to 8000 chars) | `main_topic`, `key_subtopics`, `five_line_summary` |
| 3 | **LearningPlannerAgent** | `learning_planner_agent.py` | Yes | Phase 1; PM regen if focus set | `extracted_topics` + `focus_areas` | 5 `daily_lessons`, `selected_learning_topic`, `theme` |
| 4 | **KnowledgeEnrichmentAgent** | `knowledge_enrichment_agent.py` | Yes | Phase 3; PM regen if focus set | Plan + `raw_transcript[:8000]` + web pages | `deep_content` (~180 w), `web_context` (50–80 w), `real_resources` |
| 5 | **EmailGenerationAgent** | `email_generation_agent.py` | Yes | Phase 2; PM regen with focus | Enriched lesson (+ `pm_focus_area` if set) | `subject`, `email_content` (300–400 w) |

**Supporting modules (not agents):**

| Module | Role |
|--------|------|
| `web_fetcher.py` | DDGS search → GFG + MS Learn via Jina (title + main topic queries) |
| `pm_email_service.py` | PM team email copy, manual save, regenerate (light or heavy path) |
| `BaseAgent` | LLM provider fallback (`groq` then `ollama` per `.env`) |

---

### Agent 1 — TranscriptProcessingAgent

**Type:** Rule-based (python-docx) — no AI.

| Step | What it does |
|------|--------------|
| Read DOCX | Opens each paragraph from Word |
| Clean lines | Strips leading timestamps like `12:34 ` |
| Speaker | Parses first line for name after `-` |
| Output | One `TranscriptRecord` per file |

Runs inside `Phase1Workflow` → `extract_from_folder(uploads/{session_id}/)`.

---

### Agent 2 — TopicExtractionAgent

**Type:** LLM agent (`BaseAgent`).

| Input | Limit |
|-------|-------|
| Single talk transcript | If > 8000 chars → first 4000 + last 4000 with truncation marker |

| Output field | Meaning |
|--------------|---------|
| `main_topic` | Primary subject of the talk |
| `key_subtopics` | List of subtopic title + description |
| `five_line_summary` | Short summary |
| `presentation_title` | Talk title |

Runs **once per DOCX** in Phase 1.

---

### Agent 3 — LearningPlannerAgent

**Type:** LLM agent (`BaseAgent`).

| Input | Detail |
|-------|--------|
| `extracted_topics` | All talks from Phase 1 |
| `focus_areas` | Admin: `[]` at pipeline time · PM regen: `[PM focus text]` |

| Output | Detail |
|--------|--------|
| `daily_lessons` | Exactly 5 days: title, description, activity |
| `selected_learning_topic` | Unifying theme for the week |
| `theme` | Session theme string |

When PM focus is provided, prompt requires **every lesson to reflect the focus area** and may change titles/descriptions for web search queries in the next enrichment pass.

---

### Agent 4 — KnowledgeEnrichmentAgent

**Type:** LLM agent + `web_fetcher.py`.

**Per day (5 LLM calls):**

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'clusterBkg': '#f8fafc', 'clusterBorder': '#0f172a'}}}%%
flowchart LR
    T["raw_transcript<br/>first 8000 chars<br/><i>same all days</i>"] --> KE["KnowledgeEnrichmentAgent"]
    L["lesson title"] --> WF["web_fetcher"]
    M["main_topic"] --> WF
    WF --> GFG["2× GFG 400ch"]
    WF --> MS["1× MS 1500ch"]
    GFG --> KE
    MS --> KE
    KE --> OUT["deep_content 180w<br/>web_context 50-80w"]

    linkStyle default stroke:#0f172a,stroke-width:2px
```

| Prompt section | Max size in prompt |
|----------------|-------------------|
| Transcript | 8000 chars (shared) |
| GFG excerpt | 200 chars per article |
| MS Learn | 600 chars per page |
| `deep_content` target | 180 words |
| `web_context` target | 50–80 words |

---

### Agent 5 — EmailGenerationAgent

**Type:** LLM agent (`BaseAgent`).

| Input | Source |
|-------|--------|
| `deep_content` | From Phase 3 |
| `web_context` | From Phase 3 |
| `real_resources` | GFG + MS URLs |
| `pm_focus_area` | Only on PM heavy regen path |

| Output | Constraint |
|--------|------------|
| `email_content` | Plain text sections, **300–400 words** |
| Sections | What You Will Learn Today → … → What Is Next Tomorrow |

On PM focus regen, prompt **requires** focus in Real-world Example, one Key Takeaway, and Try It Yourself.

**PM light regen (no focus)** bypasses this agent and uses `pm_email_service._build_regeneration_prompt()` instead (300–450 words, 70% main topic rule).

---

### LLM provider chain (`BaseAgent`)

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'signalColor': '#0f172a'}}}%%
sequenceDiagram
    participant Agent as Any BaseAgent
    participant Groq as Groq API
    participant Ollama as Ollama local

    Agent->>Groq: run_prompt() — first try
    alt Groq succeeds
        Groq-->>Agent: JSON response
    else Groq fails
        Agent->>Ollama: fallback try
        Ollama-->>Agent: JSON response
    end
```

Your `.env`: `LLM_PROVIDER_ORDER=groq` (Groq only unless you add `ollama`).

---

## 7. AI pipeline (Phase 1 → 3 → 2)

**Purpose:** Transform WLH DOCX transcripts into 5 enriched micro-learning emails.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'secondaryColor': '#dcfce7', 'secondaryTextColor': '#0f172a', 'secondaryBorderColor': '#166534', 'tertiaryColor': '#ede9fe', 'tertiaryTextColor': '#0f172a', 'tertiaryBorderColor': '#5b21b6', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff', 'nodeTextColor': '#0f172a', 'mainBkg': '#ffffff'}}}%%
flowchart TD
    DOCX["📁 DOCX files<br/>uploads/{session_id}/"]

    DOCX --> P1["<b>PHASE 1</b><br/>Parse + Plan"]
    P1 --> O1["transcripts.json"]
    P1 --> O2["extracted_topics.json"]
    P1 --> O3["micro_learning.json<br/>(5-day plan)"]

    O3 --> P3["<b>PHASE 3</b><br/>Enrich + Web scrape"]
    P3 --> WEB["DDGS → GFG + MS Learn<br/>(Jina Reader)"]
    WEB --> O4["enriched_learning_plan.json"]

    O4 --> P2["<b>PHASE 2</b><br/>Write emails"]
    P2 --> O5["generated_emails.json"]
    P2 --> DB[("SQLite<br/>generated_emails")]
    O4 --> CTX[("SQLite<br/>session_context")]

    classDef p1 fill:#dbeafe,stroke:#2563eb,stroke-width:2px
    classDef p3 fill:#ede9fe,stroke:#7c3aed,stroke-width:2px
    classDef p2 fill:#d1fae5,stroke:#059669,stroke-width:2px
    classDef out fill:#f8fafc,stroke:#64748b,stroke-width:1px

    class P1 p1
    class P3 p3
    class P2 p2
    class O1,O2,O3,O4,O5,DB,CTX out
```

### 7.1 Phase 1 — Parse and plan

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff'}}}%%
flowchart LR
    subgraph PHASE1["Phase 1 — phase1_workflow.py"]
        direction LR
        TP["TranscriptProcessingAgent<br/>Read DOCX paragraphs"]
        TE["TopicExtractionAgent<br/>LLM: topics + subtopics"]
        LP["LearningPlannerAgent<br/>LLM: 5-day plan"]
        TP --> TE --> LP
    end

    DOCX2[".docx files"] --> TP
    LP --> PLAN2["daily_lessons × 5"]
```

| Agent | File | Output |
|-------|------|--------|
| Transcript processing | `transcript_processing_agent.py` | Clean text, speaker name, file metadata |
| Topic extraction | `topic_extraction_agent.py` | `main_topic`, `key_subtopics`, summary per talk |
| Learning planner | `learning_planner_agent.py` | Day 1–5 title, description, activity |

### 7.2 Phase 3 — Enrichment and web context

**How context is chosen in this project:**

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff'}}}%%
flowchart TB
    subgraph INPUTS["Inputs per day"]
        L["Lesson title + description"]
        RT["raw_transcript[:8000]<br/><b>same slice for all 5 days</b>"]
        MT["Main topic from plan"]
    end

    subgraph WEB_PIPE["Web scraping"]
        Q["DDGS query from title + topic"]
        GFG["GFG via Jina — 400 char excerpt"]
        MS["MS Learn via Jina — 1500 chars"]
        Q --> GFG & MS
    end

    subgraph LLM_ENRICH["KnowledgeEnrichmentAgent"]
        DC["deep_content ~180 words"]
        WC["web_context 50–80 words"]
        RES["real_resources URLs"]
    end

    L --> Q
    MT --> Q
    RT --> LLM_ENRICH
    GFG --> LLM_ENRICH
    MS --> LLM_ENRICH
    LLM_ENRICH --> DC & WC & RES

    style RT fill:#fef3c7,stroke:#d97706,stroke-width:2px
    style LLM_ENRICH fill:#ede9fe,stroke:#7c3aed,stroke-width:2px
```

| Context piece | Source | Used for |
|---------------|--------|----------|
| Transcript | First `MAX_TRANSCRIPT_CHARS` (8000) of combined transcript | Primary facts in `deep_content` |
| Web search | Lesson title + `selected_learning_topic` | GFG + MS Learn fetch |
| GFG excerpt | Jina Reader | Up to 400 chars per article |
| MS Learn | Jina Reader | Up to 1500 chars per page |
| Wikipedia | Skipped | Network block — returns empty |

### 7.3 Phase 2 — Email generation

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff'}}}%%
flowchart LR
    ENR["Enriched lesson<br/>deep_content + web_context"] --> EG["EmailGenerationAgent"]
    EG --> OUT["subject + email_content<br/>plain text, 300–400 words"]
    OUT --> SQL[("SQLite generated_emails")]

    style ENR fill:#ede9fe,stroke:#7c3aed,stroke-width:2px
    style EG fill:#d1fae5,stroke:#059669,stroke-width:2px
```

**Email sections produced (plain text, not markdown):**

```
Subject: Day N - {title}

What You Will Learn Today
Why It Matters
Core Concept
Real-world Example
Key Takeaways  (×3)
Try It Yourself
Further Reading
What Is Next Tomorrow
```

| File | Role |
|------|------|
| `phase2_workflow.py` | Orchestrates 5 email generations, assigns `session_id` |
| `email_generation_agent.py` | LLM prompt + JSON parsing |
| `sqlite_store.py` | Persists emails + session context for PM regeneration |

---

## 8. Session lifecycle

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af'}}}%%
stateDiagram-v2
    [*] --> uploaded: Admin uploads DOCX
    uploaded --> generated: Pipeline completes successfully
    generated --> in_review: Admin submits for PM review
    in_review --> in_review: PMs customize independently

    state generated {
        [*] --> emails_ready
        emails_ready: 5 generic emails in DB
    }

    state in_review {
        [*] --> pm_editing
        pm_editing --> pm_approved: PM approves day(s)
        pm_approved: Scheduler can send on weekday
    }

    note right of in_review
        Each PM has own pm_team_emails copy.
        Generic emails unchanged.
    end note
```

| Status | Meaning | Who sees it |
|--------|---------|-------------|
| `uploaded` | DOCX saved, pipeline not run | Admin only |
| `generated` | 5 emails exist, not shared with PMs | Admin only |
| `in_review` | Visible on all PM review queues | Admin + all PMs |

---

## 9. PM workflow

Each PM works **independently** on the same admin batch. Changes by `pm1` do not affect `pm2`.

### 9.1 PM journey map

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff'}}}%%
flowchart TD
    START(["PM logs in"]) --> Q["Review Queue<br/>PMReviews.jsx"]
    Q --> SES["5-Day Overview<br/>PMReviewSession.jsx"]
    SES --> ED["Email Editor<br/>PMEmailEditor.jsx"]

    ED --> CHOICE{"Customize?"}
    CHOICE -->|"Manual edit"| SAVE["PUT save draft"]
    CHOICE -->|"Regenerate AI"| REGEN{"Focus area<br/>provided?"}
    CHOICE -->|"Skip"| TEAM

    REGEN -->|"Empty"| LIGHT["Single AI prompt<br/>pm_email_service.py"]
    REGEN -->|"Non-empty"| HEAVY["Re-plan + Re-enrich<br/>+ Generate email"]

    LIGHT --> SAVE2["Save pm_team_emails"]
    HEAVY --> SAVE2
    SAVE --> TEAM
    SAVE2 --> TEAM

    TEAM["Add team members<br/>PMTeamMembers.jsx"] --> APP["Approve day"]
    APP --> SCHED["Scheduler sends on weekday"]

    classDef pm fill:#f0fdf4,stroke:#16a34a,stroke-width:2px
    classDef decision fill:#fff7ed,stroke:#ea580c,stroke-width:2px
    classDef heavy fill:#fef3c7,stroke:#d97706,stroke-width:2px

    class START,Q,SES,ED,SAVE,SAVE2,TEAM,APP,SCHED pm
    class CHOICE,REGEN decision
    class HEAVY heavy
    class LIGHT pm
```

### 9.2 First open — copy generic to team draft

When a PM opens Day N for the first time:

1. System copies the **generic** email into `pm_team_emails` for that PM.
2. `status = draft`, `focus_area = ""`.
3. PM edits their **own copy** — admin generic emails stay unchanged.

### 9.3 Regenerate paths

#### Path A — Empty focus area (light)

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'actorBorder': '#334155', 'actorBkg': '#f1f5f9', 'actorTextColor': '#0f172a', 'signalColor': '#0f172a', 'signalTextColor': '#0f172a', 'labelBoxBkgColor': '#dbeafe', 'labelBoxBorderColor': '#1e40af', 'labelTextColor': '#0f172a', 'loopTextColor': '#0f172a', 'noteBorderColor': '#475569', 'noteBkgColor': '#fef9c3'}}}%%
sequenceDiagram
    participant PM
    participant Editor as PMEmailEditor.jsx
    participant Svc as pm_email_service.py
    participant Web as web_fetcher.py
    participant LLM

    PM->>Editor: Regenerate (no focus)
    Editor->>Svc: POST .../regenerate { focus_area: "" }
    Svc->>Svc: Load session_context + enriched lesson
    Svc->>Web: Fresh GFG + MS fetch (title-based)
    Svc->>LLM: _build_regeneration_prompt()
    Note over LLM: 70% main lesson topic<br/>transcript[:8000] + deep_content
    LLM-->>Svc: New email JSON
    Svc-->>Editor: Updated pm_team_emails (draft)
```

#### Path B — Non-empty focus area (heavy)

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'actorBorder': '#334155', 'actorBkg': '#f1f5f9', 'actorTextColor': '#0f172a', 'signalColor': '#0f172a', 'signalTextColor': '#0f172a', 'labelBoxBkgColor': '#dbeafe', 'labelBoxBorderColor': '#1e40af', 'labelTextColor': '#0f172a', 'loopTextColor': '#0f172a', 'noteBorderColor': '#475569', 'noteBkgColor': '#fef9c3'}}}%%
sequenceDiagram
    participant PM
    participant Svc as pm_email_service.py
    participant LP as LearningPlannerAgent
    participant ENR as KnowledgeEnrichmentAgent
    participant EG as EmailGenerationAgent

    PM->>Svc: Regenerate { focus_area: "Azure deployment" }
    Svc->>LP: New 5-day plan with focus_areas
    LP-->>Svc: Focused learning_plan
    Svc->>ENR: enrich_all() again
    ENR-->>Svc: New deep_content per day
    Svc->>Svc: Attach pm_focus_area + generic_topic_context
    Svc->>EG: generate(lesson)
    EG-->>Svc: Team email for this day
    Svc-->>PM: Save pm_team_emails (draft)
```

| Regenerate type | Re-runs pipeline? | Web search uses | Transcript used |
|-----------------|-------------------|-----------------|-----------------|
| **No focus** | No — single prompt | Lesson title + main topic | `raw_transcript[:8000]` |
| **With focus** | Yes — plan + enrich + email | Lesson title (not focus text) | Same shared 8000-char slice |

### 9.4 PM action reference

| Action | UI | API |
|--------|-----|-----|
| Review queue | `PMReviews.jsx` | `GET /api/pm/reviews` |
| Session overview | `PMReviewSession.jsx` | `GET /api/pm/reviews/{session}` |
| Edit / preview | `PMEmailEditor.jsx` | `GET/PUT /api/pm/team-emails/{session}/{day}` |
| Regenerate AI | `PMEmailEditor.jsx` | `POST .../regenerate` |
| Approve | `PMEmailEditor.jsx` | `POST .../approve` |
| Team roster | `PMTeamMembers.jsx` | `GET/POST/DELETE /api/pm/team-members` |

---

## 10. Email delivery

Two completely separate send paths.

### 10.1 Overview — who gets what

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff'}}}%%
flowchart TB
    subgraph GENERIC["📨 Generic email path"]
        direction TB
        GE["generated_emails<br/>(admin pipeline)"]
        RJ["recipients.json"]
        EX["Minus all PM team_members"]
        GE --> SEND1["AdminSendGeneric.jsx<br/>manual trigger"]
        RJ --> EX --> SEND1
        SEND1 --> OUT1["Outlook → generic inboxes"]
    end

    subgraph TEAM_PATH["📨 PM team email path"]
        direction TB
        PTE["pm_team_emails<br/>(PM customized)"]
        TM["team_members<br/>(per PM roster)"]
        PTE --> SCHED2["APScheduler<br/>weekdays only"]
        TM --> SCHED2
        SCHED2 --> OUT2["Outlook → team inboxes"]
    end

    classDef gen fill:#dbeafe,stroke:#1d4ed8,stroke-width:2px
    classDef team fill:#dcfce7,stroke:#15803d,stroke-width:2px

    class GE,RJ,EX,SEND1,OUT1 gen
    class PTE,TM,SCHED2,OUT2 team
```

**Rule:** Anyone on a PM `team_members` roster receives the **team version only** — they are excluded from generic blasts.

### 10.2 Plain text → styled HTML

Emails are stored as **plain text** with section headings. Before sending, `send_email.py` converts them to HTML.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff'}}}%%
flowchart LR
    TXT["email_content<br/>plain text sections"] --> FMT["_format_email_html()"]
    FMT --> HTML["Styled HTML<br/>h3 headings · ul lists · Calibri"]
    HTML --> OL["Outlook HTMLBody"]
    OL --> INBOX["Recipient inbox"]

    style TXT fill:#f8fafc,stroke:#64748b,stroke-width:2px
    style FMT fill:#fff7ed,stroke:#ea580c,stroke-width:2px
    style HTML fill:#eff6ff,stroke:#2563eb,stroke-width:2px
```

Recognized section titles: `What You Will Learn Today`, `Why It Matters`, `Core Concept`, `Real-world Example`, `Key Takeaways`, `Try It Yourself`, `Further Reading`, `What Is Next Tomorrow`.

### 10.3 Scheduler — team emails (automatic)

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff'}}}%%
flowchart TD
    CRON["⏰ APScheduler<br/>SCHEDULER_SEND_HOUR IST"] --> WD{"Monday–Friday?"}
    WD -->|No| SKIP["Skip weekend"]
    WD -->|Yes| MAP["Map weekday → Day 1–5"]
    MAP --> FIND["Find approved pm_team_emails<br/>for today's day"]
    FIND --> ROSTER["Load team_members per PM"]
    ROSTER --> SEND["send_email_via_outlook()"]
    SEND --> LOG["send_log + mark sent"]

    style CRON fill:#dcfce7,stroke:#15803d,stroke-width:2px
```

| Weekday | Email day |
|---------|-----------|
| Monday | Day 1 |
| Tuesday | Day 2 |
| Wednesday | Day 3 |
| Thursday | Day 4 |
| Friday | Day 5 |

| Component | File |
|-----------|------|
| Scheduler | `scheduler/email_scheduler.py` |
| Started on API boot | `api/main.py` → `lifespan()` |
| Outlook dispatch | `send_email.py` → `send_email_via_outlook()` |
| HTML formatting | `send_email.py` → `_format_email_html()` |

**Requirements:** Backend running on Windows · Outlook signed in · `pywin32` installed · PM approved that day · Team members added.

### 10.4 Generic send (manual)

| Step | Detail |
|------|--------|
| Trigger | Admin clicks send in `AdminSendGeneric.jsx` |
| API | `POST /api/admin/emails/send-generic` |
| Recipients | `recipients.json` minus all `team_members` emails |
| Timing | **Not** scheduled — admin chooses session + day |

Current `recipients.json` in this project:

```json
["sudarshan.jha@maqsoftware.com", "nayan.awasthi@maqsoftware.com"]
```

---

## 11. Data and storage

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryTextColor': '#0f172a'}}}%%
erDiagram
    sessions ||--o{ generated_emails : contains
    sessions ||--|| session_context : has
    users ||--o{ pm_team_emails : customizes
    users ||--o{ team_members : manages
    pm_team_emails }o--|| sessions : belongs_to
    team_members }o--|| users : pm_owned

    sessions {
        string id PK
        string status
        string docs_path
        datetime created_at
    }
    generated_emails {
        string session_id FK
        int day
        string subject
        text email_content
    }
    session_context {
        string session_id FK
        json enriched_plan
        text raw_transcript
        json extracted_topics
    }
    pm_team_emails {
        string session_id FK
        int day
        int pm_user_id FK
        string focus_area
        string status
        text email_content
    }
    team_members {
        int pm_user_id FK
        string name
        string email
    }
```

| Data | Location | Written by |
|------|----------|------------|
| Users (admin/pm) | SQLite `users` | `api/auth.py` on startup |
| Sessions | SQLite `sessions` | `admin.py` upload + pipeline |
| Generic emails | SQLite `generated_emails` | `phase2_workflow.py` |
| Session context | SQLite `session_context` | Pipeline (for PM regen) |
| PM team emails | SQLite `pm_team_emails` | `pm.py`, `pm_email_service.py` |
| Team rosters | SQLite `team_members` | `pm.py` |
| Send history | SQLite `send_log` | `admin.py`, scheduler |
| Generic recipients | `recipients.json` | Manual edit |
| JSON artifacts | `output/*.json` | `core/storage.py` |
| Uploaded DOCX | `uploads/{session_id}/` | `admin.py` |

---

## 12. How to run

```powershell
# Terminal 1 — Backend
cd "WLH_microlearning_frontend"
.\venv\Scripts\Activate.ps1
cd src
uvicorn api.main:app --reload --port 8000

# Terminal 2 — Frontend
cd "WLH_microlearning_frontend\frontend"
npm run dev
```

| URL | Purpose |
|-----|---------|
| http://localhost:5173 | React app |
| http://localhost:8000/docs | FastAPI Swagger |

**Login:** `admin` / `wlh2024` or `pm1` / `wlh2024`

**Note:** Only one WLH project can use ports 8000 + 5173 at a time. Stop other instances before starting this one.

---

## Quick recap

1. **Admin** uploads DOCX → runs pipeline → previews 5 generic emails → submits for PM review.
2. **Pipeline** runs Phase 1 (plan) → Phase 3 (enrich + web) → Phase 2 (write emails).
3. **PM** copies generic per day → edits or regenerates → adds team → approves.
4. **Scheduler** sends approved team emails Mon–Fri via Outlook HTML.
5. **Admin** can manually send generic emails to `recipients.json` (team roster excluded).
6. **Frontend** (`frontend/src/`) drives all workflows through JWT-protected REST + SSE APIs.

---

*WLH_microlearning_frontend — workflow guide with UI routes, context flow, and delivery paths.*
