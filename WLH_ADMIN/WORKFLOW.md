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

    subgraph ADM_FLOW["① ADMIN — Build generic content"]
        direction TB
        A1["📄 Upload WLH DOCX<br/><i>/admin/upload</i>"]
        A2["⚙️ Extract & Select Topic<br/><i>/admin/pipeline</i>"]
        A2b["⚙️ Generate Plan & Emails"]
        A3["👀 Preview emails<br/><i>/admin/emails</i>"]
        A5["📧 Send generic (optional)<br/><i>/admin/send</i>"]
        A1 --> A2 --> A2b --> A3
        A3 --> A5
    end

    subgraph AI_PIPE["② SYSTEM — AI pipeline (automatic)"]
        direction LR
        P1["Phase 1<br/>Plan (3-5 days)"]
        P3["Phase 3<br/>Enrich + Web"]
        P2["Phase 2<br/>Write emails"]
        P1 --> P3 --> P2
    end

    A2b --> AI_PIPE
    AI_PIPE --> A3



    subgraph SEND_GEN["④a GENERIC send — Admin manual"]
        direction TB
        G1["Load recipients.json"]
        G3["Outlook → generic inboxes"]
        G1 --> G3
    end

    A5 --> G1

    subgraph SEND_AUTO["④b AUTO send — Scheduler automatic"]
        direction TB
        S1["Scheduled Time"]
        S2["Query Scheduled Emails"]
        S3["Outlook → Recipients"]
        S1 --> S2 --> S3
    end

    classDef start fill:#fff7ed,stroke:#ea580c,stroke-width:3px,color:#9a3412
    classDef admin fill:#eff6ff,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef pipeline fill:#f5f3ff,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
    classDef generic fill:#dbeafe,stroke:#1d4ed8,stroke-width:2px,color:#1e3a8a
    classDef auto fill:#dcfce7,stroke:#15803d,stroke-width:2px,color:#14532d

    class START start
    class A1,A2,A3,A5 admin
    class P1,P3,P2 pipeline
    class G1,G3 generic
    class S1,S2,S3 auto

    linkStyle default stroke:#0f172a,stroke-width:2px
```

### Step summary

| Step | Role | What happens |
|:----:|------|--------------|
| **①** | Admin | Upload transcript → extract & select 1 topic → preview emails |
| **②** | System | AI builds multi-day plan (3-5 days) → enriches with GFG/MS Learn → writes generic emails |
| **③** | Admin | Manually sends **generic** emails to `recipients.json` |
| **④** | Scheduler | Automatically sends scheduled emails via Outlook |

**Phase order:** `1 → 3 → 2` (enrichment runs **before** email writing).

---

## 2. System architecture

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'secondaryColor': '#dcfce7', 'secondaryTextColor': '#0f172a', 'secondaryBorderColor': '#166534', 'tertiaryColor': '#ede9fe', 'tertiaryTextColor': '#0f172a', 'tertiaryBorderColor': '#5b21b6', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff', 'nodeTextColor': '#0f172a', 'mainBkg': '#ffffff'}}}%%
flowchart TB
    subgraph USERS["👤 Users"]
        ADMIN["Admin"]
        GENERIC["Generic Recipient"]
    end

    subgraph FE["🖥️ React Frontend — port 5173"]
        direction TB
        LOGIN_UI["Login.jsx"]
        ADMIN_UI["Admin pages<br/>Dashboard · Upload · Pipeline · Emails · Send"]
        API_JS["api.js — JWT client"]
    end

    subgraph BE["⚙️ FastAPI Backend — port 8000"]
        direction TB
        AUTH_R["auth.py"]
        ADMIN_R["routes/admin.py"]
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
    LOGIN_UI --> API_JS
    ADMIN --> ADMIN_UI --> API_JS

    API_JS --> AUTH_R & ADMIN_R & EMAILS_R
    ADMIN_R --> PIPE
    PIPE --> GROQ & DDGS & JINA
    PIPE --> DB & UP & OUT
    SCHED --> OUTLOOK
    ADMIN_R --> OUTLOOK
    OUTLOOK --> OL
    OL --> GENERIC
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

    subgraph ADM["🔵 Admin shell — AdminSidebar"]
        direction TB
        D1["/admin/dashboard<br/>AdminDashboard"]
        D2["/admin/upload<br/>TranscriptUpload"]
        D3["/admin/pipeline<br/>AdminPipeline"]
        D4["/admin/emails<br/>AdminEmails"]
        D5["/admin/emails/:id/:day<br/>AdminEmailViewer"]
        D6["/admin/send<br/>AdminSendGeneric"]
    end

    classDef admin fill:#eff6ff,stroke:#2563eb,stroke-width:2px
    classDef shared fill:#fff7ed,stroke:#ea580c,stroke-width:2px

    class D1,D2,D3,D4,D5,D6 admin
    class LOGIN,ROOT shared
```

### Typical user journeys

| Persona | Path through the UI |
|---------|---------------------|
| **Admin (first time)** | Login → Upload → Pipeline → Emails |
| **Admin (send blast)** | Login → Send Generic → pick session + day → confirm |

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
    end
```

| Item | Source |
|------|--------|
| Admin credentials | `.env` → `ADMIN_USERNAME`, `ADMIN_PASSWORD` |
| JWT secret | `.env` → `JWT_SECRET_KEY` |
| Route guards | `App.jsx` → `AdminLayout` |

Default logins: **`admin` / `wlh2024`**

---

## 5. Admin workflow

### 5.1 High-level steps

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff'}}}%%
flowchart LR
    U["📄 Upload DOCX"] --> R["⚙️ Extract & Select Topic"]
    R --> R2["⚙️ Generate Plan & Emails"]
    R2 --> P["👀 Preview emails"]
    P --> G["📧 Send generic (optional)"]

    style U fill:#eff6ff,stroke:#2563eb,stroke-width:2px
    style R fill:#f5f3ff,stroke:#7c3aed,stroke-width:2px
    style P fill:#eff6ff,stroke:#2563eb,stroke-width:2px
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
    Pipe->>API: POST /api/admin/sessions/{id}/extract-topics (SSE)
    API-->>Pipe: Topics extracted
    Admin->>Pipe: Select 1 Topic
    Pipe->>API: POST /api/admin/sessions/{id}/generate-plan (SSE)
    API->>API: Phase 1b → Phase 3 → Phase 2
    API->>Store: save_generated_emails + save_session_context
    API-->>Pipe: Live log events (progress bar)

    Admin->>Emails: Preview emails
    Emails->>API: GET /api/emails?session_id=
    API-->>Emails: generic emails
```

### 5.3 Admin action reference

| Action | UI page | API endpoint | Backend |
|--------|---------|--------------|---------|
| View sessions | `AdminDashboard.jsx` | `GET /api/admin/sessions` | `admin.py` |
| Upload transcripts | `TranscriptUpload.jsx` | `POST /api/admin/transcripts/upload` | `admin.py` |
| Run pipeline | `AdminPipeline.jsx` | `POST /api/admin/sessions/{id}/run-pipeline` | `admin.py` (SSE) |
| List emails | `AdminEmails.jsx` | `GET /api/emails?session_id=` | `emails.py` |
| View one email | `AdminEmailViewer.jsx` | `GET /api/emails/{session}/{day}` | `emails.py` |
| Send generic | `AdminSendGeneric.jsx` | `POST /api/admin/emails/send-generic` | `admin.py` |

---

## 6. AI agents — how they work

The system has **5 specialized agents** in `src/wlh_agent/agents/`, plus **web scraping** (`web_fetcher.py`). Four agents extend `BaseAgent` and call Groq/Ollama via `agent-framework`.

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

    A3 --> PLAN["Multi-day plan (3-5 days) + raw_transcript"]

    subgraph P3["Phase 3 — Enrich"]
        WEB["web_fetcher.py<br/>DDGS + Jina"]
        A4["KnowledgeEnrichmentAgent<br/><i>LLM × N days</i>"]
        PLAN --> WEB
        PLAN --> A4
        WEB --> A4
    end

    A4 --> ENR["deep_content + web_context"]

    subgraph P2["Phase 2 — Write emails"]
        A5["EmailGenerationAgent<br/><i>LLM × N days</i>"]
        ENR --> A5
    end

    A5 --> GEN["Generic emails"]

    classDef noLlm fill:#f1f5f9,stroke:#475569,stroke-width:2px,color:#0f172a
    classDef llm fill:#ede9fe,stroke:#5b21b6,stroke-width:2px,color:#0f172a
    classDef infra fill:#fef3c7,stroke:#b45309,stroke-width:2px,color:#0f172a
    classDef output fill:#dcfce7,stroke:#166534,stroke-width:2px,color:#0f172a

    class A1 noLlm
    class A2,A3,A4,A5 llm
    class WEB infra
    class PLAN,ENR,GEN output

    linkStyle default stroke:#0f172a,stroke-width:2px
```

### Agent reference table

| # | Agent | File | Uses LLM? | When it runs | Input | Output |
|---|-------|------|-----------|--------------|-------|--------|
| 1 | **TranscriptProcessingAgent** | `transcript_processing_agent.py` | No | Phase 1, per DOCX | `.docx` paragraphs | `transcript`, `speaker_name`, `file_name` |
| 2 | **TopicExtractionAgent** | `topic_extraction_agent.py` | Yes | Phase 1, per talk | Transcript (trimmed to 8000 chars) | `main_topic`, `key_subtopics`, `five_line_summary` |
| 3 | **LearningPlannerAgent** | `learning_planner_agent.py` | Yes | Phase 1 | Selected `extracted_topics` | 3-5 `daily_lessons` based on depth, `selected_learning_topic`, `theme` |
| 4 | **KnowledgeEnrichmentAgent** | `knowledge_enrichment_agent.py` | Yes | Phase 3 | Plan + `raw_transcript[:8000]` + web pages | `deep_content` (~180 w), `web_context` (50–80 w), `real_resources` |
| 5 | **EmailGenerationAgent** | `email_generation_agent.py` | Yes | Phase 2 | Enriched lesson | `subject`, `email_content` (300–400 w) |

**Supporting modules (not agents):**

| Module | Role |
|--------|------|
| `web_fetcher.py` | DDGS search → GFG + MS Learn via Jina (title + main topic queries) |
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
| `extracted_topics` | Selected talk(s) from Phase 1 |
| `focus_areas` | Admin: `[]` at pipeline time · PM regen: `[PM focus text]` |

| Output | Detail |
|--------|--------|
| `daily_lessons` | 3 to 5 days (configured): title, description, activity |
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

**Purpose:** Transform WLH DOCX transcripts into multi-day enriched micro-learning emails.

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
        AS(["Admin Selects 1 Topic"])
        LP["LearningPlannerAgent<br/>LLM: multi-day plan"]
        TP --> TE --> AS --> LP
    end

    DOCX2[".docx files"] --> TP
    LP --> PLAN2["daily_lessons × N"]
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

## 9. Email delivery

There is one scheduled send path and one manual send path.

### 9.1 Overview — who gets what

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff'}}}%%
flowchart TB
    subgraph GENERIC["📨 Generic email path"]
        direction TB
        GE["generated_emails<br/>(admin pipeline)"]
        RJ["recipients.json"]
        GE --> SEND1["AdminSendGeneric.jsx<br/>manual trigger"]
        RJ --> SEND1
        SEND1 --> OUT1["Outlook → generic inboxes"]
    end

    classDef gen fill:#dbeafe,stroke:#1d4ed8,stroke-width:2px
    classDef team fill:#dcfce7,stroke:#15803d,stroke-width:2px

    class GE,RJ,EX,SEND1,OUT1 gen
```



### 9.2 Plain text → styled HTML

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

### 9.3 Scheduler — automated emails

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryColor': '#dbeafe', 'primaryTextColor': '#0f172a', 'primaryBorderColor': '#1e40af', 'clusterBkg': '#f1f5f9', 'clusterBorder': '#334155', 'edgeLabelBackground': '#ffffff'}}}%%
flowchart TD
    CRON["⏰ APScheduler<br/>SCHEDULER_SEND_HOUR IST"] --> WD{"Monday–Friday?"}
    WD -->|No| SKIP["Skip weekend"]
    WD -->|Yes| MAP["Map weekday → Day 1–5"]
    MAP --> FIND["Find scheduled emails<br/>for today's day"]
    FIND --> SEND["send_email_via_outlook()"]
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

**Requirements:** Backend running on Windows · Outlook signed in · `pywin32` installed · Emails generated.

### 9.4 Generic send (manual)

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

## 10. Data and storage

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px', 'lineColor': '#0f172a', 'primaryTextColor': '#0f172a'}}}%%
erDiagram
    sessions ||--o{ generated_emails : contains
    sessions ||--|| session_context : has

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
```

| Data | Location | Written by |
|------|----------|------------|
| Users (admin/pm) | SQLite `users` | `api/auth.py` on startup |
| Sessions | SQLite `sessions` | `admin.py` upload + pipeline |
| Generic emails | SQLite `generated_emails` | `phase2_workflow.py` |
| Session context | SQLite `session_context` | Pipeline (for PM regen) |
| Send history | SQLite `send_log` | `admin.py`, scheduler |
| Generic recipients | `recipients.json` | Manual edit |
| JSON artifacts | `output/*.json` | `core/storage.py` |
| Uploaded DOCX | `uploads/{session_id}/` | `admin.py` |

---

## 11. How to run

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

**Login:** `admin` / `wlh2024` 

**Note:** Only one WLH project can use ports 8000 + 5173 at a time. Stop other instances before starting this one.

---

## Quick recap

1. **Admin** uploads DOCX → runs pipeline → previews 5 generic emails → submits for PM review.
2. **Pipeline** runs Phase 1 (plan) → Phase 3 (enrich + web) → Phase 2 (write emails).
3. **Scheduler** sends automated emails Mon–Fri via Outlook HTML.
4. **Admin** can manually send generic emails to `recipients.json`.
5. **Frontend** (`frontend/src/`) drives all workflows through JWT-protected REST + SSE APIs.

---

*WLH_microlearning_frontend — workflow guide with UI routes, context flow, and delivery paths.*
