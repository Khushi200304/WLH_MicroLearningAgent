# WLH Admin — Platform Document

**Product:** WLH Micro-Learning Admin  
**Organization:** MAQ Software  
**Purpose:** Convert Weekly Learning Hour (WLH) session transcripts into multi-day micro-learning email courses  
**Version:** 3.0 (Admin-only)  
**Date:** July 2026

---

## 1. Product Summary

WLH Admin is an internal web platform that automates the conversion of WLH session materials (Word transcripts + optional PowerPoint slides) into structured daily learning emails. An admin uploads content, runs an AI pipeline, previews generated emails, and sends or schedules delivery to engineers via SMTP.

**Primary users:** WLH program admin (single role)  
**Primary output:** 3–5 day micro-learning email tracks per selected topic, with MCQ quizzes and verified reading links

---

## 2. Features

### 2.1 Admin Portal (UI)

| # | Feature | Description |
|---|---------|-------------|
| 1 | **Secure login** | JWT-based admin authentication |
| 2 | **Dashboard** | View all upload sessions, status, and email counts |
| 3 | **File upload** | Upload `.docx` transcripts and optional `.pptx` slide decks per session |
| 4 | **Topic extraction** | AI extracts main topics, subtopics, entities, demos from transcripts |
| 5 | **Topic selection** | Admin chooses which extracted topics become email courses |
| 6 | **Pipeline runner** | One-click generate: plan → enrich → write emails with live progress logs |
| 7 | **Email preview** | Browse generated emails by session and day |
| 8 | **Manual send** | Send Day N (all topics) or all emails to `recipients.json` list |
| 9 | **Scheduled send** | Auto-send Mon–Fri mapped to topic days 1–5 at configured time |
| 10 | **Multi-track support** | Each topic gets its own independent 3–5 day learning track |
| 11 | **Styled HTML emails** | Newsletter layout with sections, quiz block, and answer key |

### 2.2 AI Pipeline

| # | Capability | Details |
|---|------------|---------|
| 1 | **Topic extraction** | Groq/Ollama reads DOCX; chunks long transcripts at 8,000 chars |
| 2 | **Learning planner** | 3–5 day plan per topic based on content depth |
| 3 | **Knowledge enrichment** | Transcript excerpt + GeeksForGeeks/MS Learn + PPT slide RAG per lesson |
| 4 | **Email generation** | 450–550 word emails with 9 fixed sections + 3 MCQs |
| 5 | **Validation & retry** | Up to 3 retries; auto-repair for MCQ and Further Reading links |
| 6 | **PPT RAG** | ChromaDB indexes slides; top 5 relevant slides retrieved per lesson |

### 2.3 Data & Integration

| # | Component | Role |
|---|-----------|------|
| 1 | **SQLite** | Sessions, emails, schedules, session context |
| 2 | **ChromaDB** | Vector store for PPT slide search |
| 3 | **File storage** | `uploads/`, `output/` JSON artifacts |
| 4 | **SMTP** | Email delivery (Gmail / Microsoft 365) |
| 5 | **APScheduler** | Background Mon–Fri email scheduler |

### 2.4 Planned / Not Yet Built

| Item | Status |
|------|--------|
| CC/BCC on outbound emails | Not implemented |
| Markdown transcript/slide upload | Not implemented |
| PM role / team-specific rosters | Removed (admin-only) |
| HTML preview in email viewer | Plain text preview only |

---

## 3. Execution Flow — Block Diagram

High-level blocks showing how the platform is executed end-to-end.

```mermaid
flowchart TB
    subgraph INPUT["INPUT BLOCK"]
        A1[Admin logs in]
        A2[Upload DOCX transcript]
        A3[Upload PPTX slides optional]
    end

    subgraph STORE["STORAGE BLOCK"]
        B1[(SQLite: sessions)]
        B2[File system: uploads/]
        B3[(ChromaDB: slide vectors)]
    end

    subgraph PHASE1A["PHASE 1a — EXTRACT"]
        C1[Parse DOCX text]
        C2[Parse PPTX slides]
        C3[AI: extract topics]
        C4[Admin selects topics]
    end

    subgraph PHASE1B["PHASE 1b — PLAN"]
        D1[AI: 3-5 day plan per topic]
        D2[Independent tracks per topic]
    end

    subgraph PHASE3["PHASE 3 — ENRICH"]
        E1[Transcript chunk per lesson]
        E2[Web fetch GFG + MS Learn]
        E3[PPT RAG top 5 slides]
        E4[AI: deep content per lesson]
    end

    subgraph PHASE2["PHASE 2 — GENERATE"]
        F1[AI: write email per lesson]
        F2[Validate MCQ + sections]
        F3[Save to SQLite]
    end

    subgraph OUTPUT["OUTPUT BLOCK"]
        G1[Admin previews emails]
        G2[Send now or schedule Mon-Fri]
        G3[SMTP to recipients.json]
        G4[Engineers receive HTML emails]
    end

    A1 --> A2 --> A3
    A3 --> B1 & B2
    A3 --> C2 --> B3
    A3 --> C1 --> C3 --> C4
    C4 --> D1 --> D2
    D2 --> E1 & E2 & E3 --> E4
    E4 --> F1 --> F2 --> F3
    F3 --> G1 --> G2 --> G3 --> G4
```

### 3.1 Simplified Block View (for presentations)

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│   UPLOAD    │───▶│   EXTRACT   │───▶│    PLAN     │───▶│   ENRICH    │───▶│  GENERATE   │
│ DOCX + PPTX │    │   TOPICS    │    │ 3-5 days/   │    │ transcript  │    │   EMAILS    │
│             │    │  + select   │    │   topic     │    │ web + PPT   │    │  + MCQ quiz │
└─────────────┘    └─────────────┘    └─────────────┘    └─────────────┘    └──────┬──────┘
                                                                                    │
                     ┌─────────────┐    ┌─────────────┐                            │
                     │  LEARNERS   │◀───│ SEND/SCHED  │◀───────────────────────────┘
                     │  (inbox)    │    │    SMTP     │
                     └─────────────┘    └─────────────┘
```

### 3.2 Admin Screen Flow

```
Login → Dashboard → Upload → Pipeline (Extract → Select → Generate) → Emails (Preview) → Send Generic
```

---

## 4. Technical Architecture Diagram

```mermaid
flowchart LR
    subgraph CLIENT["Client Layer"]
        UI[React + Vite\nPort 5173]
    end

    subgraph API["API Layer"]
        FAST[FastAPI + Uvicorn\nPort 8000]
        AUTH[JWT Auth]
        SSE[SSE Progress Stream]
    end

    subgraph ORCH["Orchestration Layer"]
        P1[Phase 1 Workflow\nExtract + Plan]
        P3[Phase 3 Workflow\nEnrichment]
        P2[Phase 2 Workflow\nEmail Generation]
    end

    subgraph AGENTS["AI Agents"]
        TPA[Transcript Processing]
        TEA[Topic Extraction]
        LPA[Learning Planner]
        KEA[Knowledge Enrichment]
        EGA[Email Generation]
    end

    subgraph LLM["LLM Providers"]
        GROQ[Groq API\nllama-3.3-70b]
        OLLAMA[Ollama Local\nfallback]
    end

    subgraph DATA["Data Layer"]
        SQL[(SQLite\nwlh_agent.db)]
        CHROMA[(ChromaDB\nchroma_db/)]
        FILES[File System\nuploads/ output/]
    end

    subgraph EXTERNAL["External Services"]
        WEB[DuckDuckGo + Jina Reader\nGFG / MS Learn]
        SMTP[SMTP Server\nGmail / M365]
    end

    subgraph SCHED["Scheduler"]
        APS[APScheduler\nMon-Fri cron]
    end

    UI -->|REST + JWT| FAST
    FAST --> AUTH
    FAST --> SSE
    FAST --> P1 & P3 & P2
    P1 --> TPA & TEA & LPA
    P3 --> KEA
    P2 --> EGA
    TEA & LPA & KEA & EGA --> GROQ
    TEA & LPA & KEA & EGA -.-> OLLAMA
    KEA --> WEB
    KEA --> CHROMA
    P1 & P2 & P3 --> SQL
    P1 & P2 & P3 --> FILES
    FAST --> APS
    APS --> SMTP
    P2 --> SMTP
```

### 4.1 Layer Summary

| Layer | Technology | Responsibility |
|-------|------------|----------------|
| **Presentation** | React 19, Vite | Admin UI, pipeline controls, email preview |
| **API** | FastAPI, Uvicorn | Routes, auth, file upload, SSE streaming |
| **Orchestration** | Python workflows | Phase 1a/1b, 3, 2 sequencing |
| **AI** | Groq + Ollama | Topic extraction, planning, enrichment, email writing |
| **Vector DB** | ChromaDB | PPT slide semantic search (RAG) |
| **Relational DB** | SQLite | Sessions, emails, schedules |
| **Email** | SMTP + HTML renderer | Delivery to learners |
| **Scheduler** | APScheduler | Automated weekday sends |

### 4.2 Deployment Topology (Recommended Production)

```mermaid
flowchart TB
    subgraph AZURE["Azure / Cloud VM (single VM is enough for pilot)"]
        NGINX[Nginx reverse proxy\nHTTPS]
        BE[FastAPI backend]
        FE[Static React build]
        DB[(SQLite or migrate to Azure SQL)]
        CHROMA[(ChromaDB volume)]
        FILES[Persistent disk\nuploads + output]
    end

    subgraph EXTERNAL2["Managed / External"]
        GROQ2[Groq API]
        SMTP2[Microsoft 365 SMTP]
    end

    USER[Admin browser] --> NGINX
    NGINX --> FE
    NGINX --> BE
    BE --> DB & CHROMA & FILES
    BE --> GROQ2 & SMTP2
```

---

## 5. LLM Call Model (for cost estimation)

Typical **one session**, **2 topics selected**, **4 days per topic** = **8 emails**:

| Phase | LLM calls (approx.) | Notes |
|-------|---------------------|-------|
| Topic extraction | 1–3 per DOCX | +1 per 8K transcript chunk |
| Learning plan | 1 per topic | 2 calls |
| Enrichment | 1 per lesson | 8 calls |
| Email generation | 1 per lesson (+retries) | 8–15 calls |
| **Total** | **~20–30 calls** | Per full pipeline run |

---

## 6. Cost Estimation

Estimates for running WLH Admin **efficiently** at MAQ Software scale. Prices are indicative (USD, 2026); verify with vendor pricing pages.

### 6.1 Scenario Definitions

| Scenario | Sessions/month | Topics/session | Recipients | LLM strategy |
|----------|----------------|--------------|------------|--------------|
| **Pilot** | 4 | 2 | 50 | Ollama primary |
| **Team** | 8 | 2 | 200 | Groq primary |
| **Production** | 16 | 2 | 500 | Groq + caching |

---

### 6.2 Option A — Most Cost-Efficient (Pilot / Dev)

**Strategy:** Run Ollama locally on a dev machine or small VM; use Groq only as fallback.

| Item | Cost/month | Notes |
|------|------------|-------|
| **Ollama (local)** | $0 | Requires GPU machine (see hardware below) |
| **Groq API (fallback)** | $0–$5 | Free tier; minimal if Ollama handles most runs |
| **SMTP (M365/Gmail)** | $0 | Use existing company mailbox |
| **Hosting** | $0 | Run on developer laptop or existing dev server |
| **ChromaDB + SQLite** | $0 | Local file-based |
| **Total** | **~$0–$5/month** | Best for testing and demos |

**Hardware for efficient Ollama (one-time / existing):**
- 16 GB RAM minimum, 32 GB recommended
- NVIDIA GPU with 8+ GB VRAM (optional but faster)
- Or CPU-only with smaller model (`gemma3`) — slower but free

---

### 6.3 Option B — Balanced (Recommended for Team Use)

**Strategy:** Groq primary (`llama-3.3-70b-versatile`); single Azure VM for app hosting.

| Item | Cost/month | Notes |
|------|------------|-------|
| **Groq API** | $15–$50 | ~8 sessions × ~25 calls; varies with retries & transcript length |
| **Azure VM (B2s)** | ~$30–$40 | 2 vCPU, 4 GB RAM — enough for API + SQLite + ChromaDB at low scale |
| **Azure Disk (64 GB)** | ~$5 | uploads, chroma_db, backups |
| **SMTP (Microsoft 365)** | $0 | Included with MAQ M365 license |
| **Domain + SSL** | $0 | Use company domain / Let's Encrypt |
| **Total** | **~$50–$95/month** | Good balance of speed and cost |

**Groq cost breakdown (estimate):**
- ~200 LLM calls/month (8 sessions × 25 calls)
- ~500K–1.5M input tokens + ~200K output tokens/month
- Groq pricing is low per token; main risk is **rate limits**, not cost

---

### 6.4 Option C — Production (Higher Scale)

**Strategy:** Dedicated VM, Groq paid tier, optional Azure SQL, monitoring.

| Item | Cost/month | Notes |
|------|------------|-------|
| **Groq API** | $50–$150 | 16 sessions, more topics, retries |
| **Azure VM (B2ms / D2s)** | ~$70–$120 | 2–4 vCPU, 8–16 GB RAM |
| **Azure SQL (Basic)** | ~$5–$15 | Optional; replace SQLite for multi-user reliability |
| **Azure Blob Storage** | ~$2–$5 | uploads + backups |
| **Application Insights** | ~$0–$10 | Monitoring and alerts |
| **SMTP** | $0 | M365 |
| **Total** | **~$130–$300/month** | For 500 recipients, 16 sessions/month |

---

### 6.5 Cost Optimization Tips

| Tip | Savings |
|-----|---------|
| Set `LLM_PROVIDER_ORDER=ollama,groq` for dev | Avoids Groq rate limits and cost |
| Process 1–2 topics per session, not all | Fewer plan/enrich/email calls |
| Pre-trim long transcripts before upload | Fewer extraction chunks |
| Skip PPT if not needed | Faster runs; less ChromaDB storage |
| Batch sessions weekly, not daily | Predictable LLM usage |
| Use `MIN_LEARNING_DAYS=3` when content is light | Fewer emails per topic |

---

### 6.6 Hidden / Non-API Costs

| Cost | Estimate | Notes |
|------|----------|-------|
| **Admin time** | 30–60 min/session | Upload, review, send |
| **Engineer email noise** | Low | 1–2 emails per topic per day when scheduled |
| **Groq rate-limit delays** | Time cost | Retry/backoff; use Ollama fallback |
| **OneDrive sync** | $0 | If dev folder is on OneDrive — watch path sync conflicts |

---

## 7. Recommended Setup for MAQ Software

| Priority | Recommendation |
|----------|----------------|
| **Short term (pilot)** | Local dev: Ollama + Groq fallback; M365 SMTP; SQLite |
| **Team rollout** | Azure B2s VM; Groq primary; HTTPS via Nginx; backup `wlh_agent.db` weekly |
| **Scale** | Azure SQL; separate blob for uploads; consider Redis queue if pipeline concurrency grows |

---

## 8. Security & Compliance Notes

- `.env` and `recipients.json` must never be committed to Git
- JWT secret must be changed in production
- SMTP credentials should use app passwords, not user login passwords
- Uploaded transcripts may contain internal MAQ content — restrict VM access
- ChromaDB and SQLite contain session data — encrypt disk at rest in production

---

## 9. Appendix — Tech Stack Quick Reference

```
Frontend:     React 19, Vite, React Router
Backend:      FastAPI, Uvicorn, APScheduler
AI:           Groq (llama-3.3-70b-versatile), Ollama (fallback)
Documents:    python-docx, python-pptx
Vector DB:    ChromaDB
Database:     SQLite
Email:        SMTP + custom HTML renderer (send_email.py)
Auth:         JWT (admin-only)
```

---

*Document generated for WLH Admin platform planning. Update cost figures when vendor pricing changes.*
