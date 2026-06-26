# WLH Micro-Learning System Data Flow Diagram

This document illustrates the flow of data through the WLH Micro-Learning System, tracing the path from raw transcript uploads to the final delivery of personalized micro-learning emails.

## High-Level Data Flow

```mermaid
flowchart TD
    %% External Inputs
    Admin([Admin User]) -->|Uploads DOCX files| UploadsDir[uploads/]
    
    %% Storage & Persistence
    UploadsDir --> |Raw Text| Phase1
    DB[(SQLite: wlh_agent.db)]
    
    %% Phase 1: Parsing & Planning
    subgraph Phase1 [Phase 1: Parsing & Planning]
        direction TB
        TPA(TranscriptProcessingAgent) -->|transcripts.json| TEA(TopicExtractionAgent)
        TEA -->|extracted_topics.json| AdminSelect([Admin Selects 1 Topic])
        AdminSelect --> LPA(LearningPlannerAgent)
        LPA -->|micro_learning.json\n(multi-day plan)| Phase3
    end
    
    %% Phase 3: Enrichment
    subgraph Phase3 [Phase 3: Knowledge Enrichment]
        direction TB
        WF[Web Fetcher\n(DDGS & Jina)] -.->|Search Queries| Web(GFG / MS Learn)
        Web -.->|Excerpts| WF
        WF -->|Web Context| KEA(KnowledgeEnrichmentAgent)
        LPA -->|Plan & Transcript| KEA
        KEA -->|enriched_learning_plan.json| Phase2
    end
    
    %% Phase 2: Email Generation
    subgraph Phase2 [Phase 2: Email Generation]
        direction TB
        EGA(EmailGenerationAgent) -->|generated_emails.json| EmailStorage[Generic Emails Storage]
        EmailStorage -->|Save Generic Drafts| DB
    end
    
    Phase3 --> EGA

    %% Context storage
    Phase3 -->|Save session_context\n(Enriched Plan + Raw Transcript)| DB
    
    %% Delivery Flow
    subgraph Delivery [Email Delivery]
        direction TB
        Sched(APScheduler) -->|Queries Scheduled Emails| DB
        Sched -->|Triggers| OutlookCOM[send_email.py\n(Outlook COM)]
        Admin -->|Manual Generic Send| OutlookCOM
        OutlookCOM -->|Dispatches via Outlook| EndUsers([End Users])
    end
    
    DB --> Delivery

    %% Styling
    classDef storage fill:#f9f9f9,stroke:#333,stroke-width:2px;
    classDef process fill:#e1f5fe,stroke:#0288d1,stroke-width:2px;
    classDef external fill:#fff3e0,stroke:#f57c00,stroke-width:2px;
    
    class UploadsDir,DB storage;
    class TPA,TEA,LPA,WF,KEA,EGA,Sched,OutlookCOM process;
    class Web,Admin,EndUsers external;
```

### Data Flow Breakdown

1. **Input Phase:**
   - The **Admin User** uploads `DOCX` files.
   - These are stored in the local file system under `uploads/{session_id}/`.

2. **Phase 1 (Parse and Plan):**
   - **TranscriptProcessingAgent:** Reads the DOCX paragraphs, extracting raw transcript data and speaker names. This data is output to `transcripts.json`.
   - **TopicExtractionAgent:** Takes the transcript text (up to 8,000 characters) and queries the LLM to output the main topics, subtopics, and summaries into `extracted_topics.json`.
   - **Admin Topic Selection:** The Admin user selects a single topic from the extracted topics to proceed with.
   - **LearningPlannerAgent:** Processes the selected topic using the LLM to structure a coherent multi-day (3-5 days) curriculum, outputting it to `micro_learning.json`.

3. **Phase 3 (Knowledge Enrichment):**
   - **Web Fetcher:** Uses DuckDuckGo Search (DDGS) to find relevant articles from GeeksforGeeks and Microsoft Learn. It then uses the Jina Reader API to extract text excerpts (400 to 1,500 characters).
   - **KnowledgeEnrichmentAgent:** Takes the generated multi-day plan, raw transcript chunks, and scraped web context. It queries the LLM to create detailed explanations (`deep_content` and `web_context`). The result is saved as `enriched_learning_plan.json`.

4. **Phase 2 (Email Generation):**
   - **EmailGenerationAgent:** Utilizes the enriched lesson plans and the LLM to draft the actual email text (sections like "Why It Matters", "Real-world Example").
   - The outputs are logged to `generated_emails.json` and saved into the **SQLite database** (`wlh_agent.db`) as generic drafts.
   - Concurrently, the enriched plan and raw transcript are saved to the `session_context` table in the database.

5. **Delivery via Outlook:**
   - **APScheduler** runs at predefined times, querying the database for scheduled emails.
   - It invokes `send_email.py`, which uses pywin32 to interface with the local Microsoft Outlook instance.
   - Emails are dispatched from the host's Outlook account to the end users, and the transmission is logged in the `send_log` table.
