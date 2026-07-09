"""Admin routes: transcript upload, pipeline, email send & scheduling."""
import json
import sys
import traceback
from pathlib import Path
from typing import AsyncGenerator, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from api.auth import require_admin
from api.session_utils import backfill_session_names, refresh_session_name
from wlh_agent.config import load_settings
from wlh_agent.core.session_naming import build_session_name
from wlh_agent.db.sqlite_store import SQLiteStore

_SRC_DIR = Path(__file__).resolve().parents[3]
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

router = APIRouter(prefix="/api/admin", tags=["admin"])

_pipeline_running = False


def _store() -> SQLiteStore:
    return SQLiteStore(load_settings().database_file)


def _topic_match_key(topic: dict) -> tuple[str, str]:
    return (topic.get("file_name") or "", topic.get("main_topic") or "")


def _derive_selected_topics(
    all_topics: list[dict],
    enriched_plan: dict | None,
) -> list[dict]:
    """Map topic tracks from a generated plan back to extracted topic records."""
    if not all_topics:
        return []
    if not enriched_plan:
        return list(all_topics)

    tracks = enriched_plan.get("topic_tracks") or []
    if not tracks:
        return list(all_topics)

    track_keys = {_topic_match_key(track) for track in tracks}
    track_topics = {
        (track.get("main_topic") or "").strip().lower()
        for track in tracks
        if track.get("main_topic")
    }

    selected: list[dict] = []
    for topic in all_topics:
        key = _topic_match_key(topic)
        main_topic = (topic.get("main_topic") or "").strip().lower()
        if key in track_keys or main_topic in track_topics:
            selected.append(topic)
    return selected


class SendGenericRequest(BaseModel):
    session_id: str
    day: Optional[int] = None  # topic_day across all tracks (not global sequence day)


class ScheduleEmailRequest(BaseModel):
    session_id: str
    day: Optional[int] = None  # topic_day; null = auto-map weekday to topic day 1–4
    days_of_week: str = "mon,tue,wed,thu,fri"
    send_time: str = "09:00"


@router.get("/sessions")
def list_sessions(current_user: dict = Depends(require_admin)):
    store = _store()
    return backfill_session_names(store, store.list_sessions())


@router.get("/sessions/{session_id}/pipeline-state")
def get_session_pipeline_state(
    session_id: str,
    current_user: dict = Depends(require_admin),
):
    """Return saved extraction/plan state so the UI can resume at Step 2/3."""
    store = _store()
    session = store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    context = store.get_session_context(session_id) or {}
    extracted_topics = context.get("extracted_topics") or []
    enriched_plan = context.get("enriched_plan") or {}
    selected_topics = _derive_selected_topics(extracted_topics, enriched_plan)
    email_count = store.count_generated_emails(session_id)

    return {
        "session_id": session_id,
        "session_name": session.get("session_name") or "",
        "extracted_topics": extracted_topics,
        "selected_topics": selected_topics,
        "topics_extracted": len(extracted_topics) > 0,
        "email_count": email_count,
        "has_emails": email_count > 0,
        "pipeline_complete": email_count > 0,
    }


@router.post("/transcripts/upload")
async def upload_transcripts(
    transcript_files: Optional[list[UploadFile]] = File(None),
    ppt_files: Optional[list[UploadFile]] = File(None),
    session_id: Optional[str] = Form(None),
    current_user: dict = Depends(require_admin),
):
    settings = load_settings()
    session_id = session_id or str(uuid4())
    upload_dir = settings.uploads_dir / session_id
    
    transcripts_dir = upload_dir / "transcripts"
    ppts_dir = upload_dir / "ppts"
    transcripts_dir.mkdir(parents=True, exist_ok=True)
    ppts_dir.mkdir(parents=True, exist_ok=True)

    saved = []
    if transcript_files:
        for f in transcript_files:
            if not f.filename or not f.filename.lower().endswith(".docx"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Only .docx files allowed for transcripts: {f.filename}",
                )
            dest = transcripts_dir / f.filename
            content = await f.read()
            dest.write_bytes(content)
            saved.append(f.filename)

    if ppt_files:
        for f in ppt_files:
            if not f.filename or not f.filename.lower().endswith(".pptx"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Only .pptx files allowed for presentations: {f.filename}",
                )
            dest = ppts_dir / f.filename
            content = await f.read()
            dest.write_bytes(content)
            saved.append(f.filename)

    store = _store()
    session_name = build_session_name(upload_dir=upload_dir)
    existing = store.get_session(session_id)
    if existing:
        store.ensure_session_record(session_id, str(upload_dir))
        store.update_session_name(session_id, session_name)
    else:
        store.create_session(str(upload_dir), session_id, session_name=session_name)

    return {
        "session_id": session_id,
        "session_name": session_name,
        "docs_path": str(upload_dir),
        "files": saved,
    }


class GeneratePlanRequest(BaseModel):
    selected_topics: list[dict]

@router.post("/sessions/{session_id}/extract-topics")
def extract_topics_pipeline(
    session_id: str,
    current_user: dict = Depends(require_admin),
):
    global _pipeline_running
    if _pipeline_running:
        raise HTTPException(status_code=409, detail="Pipeline is already running")

    store = _store()
    session = store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    docs_path = Path(session["docs_path"])
    transcripts_dir = docs_path / "transcripts"
    check_dir = transcripts_dir if transcripts_dir.exists() else docs_path
    
    if not check_dir.exists() or not list(check_dir.glob("*.docx")):
        raise HTTPException(status_code=400, detail="No DOCX files in session upload folder")

    async def event_stream() -> AsyncGenerator[str, None]:
        global _pipeline_running
        _pipeline_running = True

        def emit(msg: str, event: str = "message") -> str:
            return f"event: {event}\ndata: {json.dumps({'message': msg})}\n\n"

        try:
            yield emit("Phase 1a: Extracting Topics started…", "start")
            settings = load_settings()

            from wlh_agent.orchestration.phase1_workflow import Phase1Workflow

            p1_extract = await Phase1Workflow(settings).extract_topics(
                docs_dir=docs_path,
                session_id=session_id,
            )
            
            # Stash extracted topics into session context so we can use them later
            store.save_session_context(
                session_id=session_id,
                enriched_plan={},
                raw_transcript=p1_extract.raw_transcript,
                generic_emails=[],
                extracted_topics=p1_extract.extracted_topics,
                transcripts=p1_extract.transcripts,
            )

            main_topics = [
                topic.get("main_topic", "")
                for topic in p1_extract.extracted_topics
                if topic.get("main_topic")
            ]
            session_name = refresh_session_name(
                store,
                session_id,
                docs_path,
                main_topics=main_topics,
            )
            yield emit(f"Session name: {session_name}")

            # Emit the payload with the extracted topics to the frontend via a specific event
            topics_payload = json.dumps({"topics": p1_extract.extracted_topics})
            yield f"event: topics_extracted\ndata: {topics_payload}\n\n"
            
            yield emit(f"Phase 1a done: extracted {len(p1_extract.extracted_topics)} topics")
            if p1_extract.ppt_records:
                yield emit(
                    f"Ingested PPT slides from {len(p1_extract.ppt_records)} presentation(s) into vector store"
                )
            yield emit("Waiting for Admin topic selection...", "done")

        except Exception as exc:
            tb = traceback.format_exc()
            yield emit(f"ERROR: {exc}\n{tb}", "error")
        finally:
            _pipeline_running = False

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/sessions/{session_id}/generate-plan")
def generate_plan_pipeline(
    session_id: str,
    body: GeneratePlanRequest,
    current_user: dict = Depends(require_admin),
):
    global _pipeline_running
    if _pipeline_running:
        raise HTTPException(status_code=409, detail="Pipeline is already running")

    store = _store()
    session = store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Load session context to get transcripts
    context = store.get_session_context(session_id)
    if not context or "transcripts" not in context:
        raise HTTPException(status_code=400, detail="Transcripts not found in session context. Run extraction first.")

    transcripts = context.get("transcripts", [])
    raw_transcript = context.get("raw_transcript", "")
    all_extracted_topics = list(context.get("extracted_topics") or [])
    all_transcripts = list(transcripts)

    if not body.selected_topics:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Select at least one topic before generating the plan.",
        )

    selected_topics = body.selected_topics
    file_to_transcript = {t.get("file_name"): t for t in all_transcripts}
    ordered_transcripts = []
    for topic in selected_topics:
        file_name = topic.get("file_name")
        if file_name and file_name in file_to_transcript:
            ordered_transcripts.append(file_to_transcript[file_name])
    pipeline_transcripts = ordered_transcripts
    pipeline_topics = selected_topics
    main_topics = [
        topic.get("main_topic", "")
        for topic in selected_topics
        if topic.get("main_topic")
    ]
    session_name = refresh_session_name(
        store,
        session_id,
        session["docs_path"],
        main_topics=main_topics,
    )

    async def event_stream() -> AsyncGenerator[str, None]:
        global _pipeline_running
        _pipeline_running = True

        def emit(msg: str, event: str = "message") -> str:
            return f"event: {event}\ndata: {json.dumps({'message': msg})}\n\n"

        try:
            yield emit(f"Session: {session_name}", "start")
            yield emit("Phase 1b: Generating Plan started…", "start")
            settings = load_settings()

            from wlh_agent.orchestration.phase1_workflow import Phase1Workflow

            p1_plan = await Phase1Workflow(settings).generate_plan(
                selected_topics=selected_topics,
                focus_areas=[],
            )
            
            yield emit(
                f"Phase 1b done: "
                f"{len(p1_plan.learning_plan.get('topic_tracks', []))} topic track(s), "
                f"{len(p1_plan.learning_plan.get('daily_lessons', []))} lessons planned "
                f"({p1_plan.learning_plan.get('min_learning_days', 3)}–"
                f"{p1_plan.learning_plan.get('max_learning_days', 5)} days per topic)."
            )

            yield emit("Phase 3: Enriching lessons with extended web content…")
            from wlh_agent.core.vector_store import try_create_ppt_vector_store
            from wlh_agent.orchestration.phase3_workflow import Phase3Workflow

            vector_store = try_create_ppt_vector_store(settings.chroma_persist_dir)

            p3 = await Phase3Workflow(settings).run(
                learning_plan=p1_plan.learning_plan,
                transcript_text=raw_transcript,
                transcripts=pipeline_transcripts,
                extracted_topics=pipeline_topics,
                vector_store=vector_store,
                session_id=session_id,
            )
            yield emit(
                f"Phase 3 done: {len(p3.enriched_plan['daily_lessons'])} enriched lessons"
            )

            yield emit("Phase 2: Generating emails…")
            from wlh_agent.orchestration.phase2_workflow import Phase2Workflow

            p2 = await Phase2Workflow(settings).run(
                p3.enriched_plan,
                session_id=session_id,
            )
            
            store.save_session_context(
                session_id=session_id,
                enriched_plan=p3.enriched_plan,
                raw_transcript=raw_transcript,
                generic_emails=p2.generated_emails,
                extracted_topics=all_extracted_topics or selected_topics,
                transcripts=all_transcripts or pipeline_transcripts,
            )
            store.ensure_session_record(session_id, session["docs_path"])

            yield emit(f"Phase 2 done: {len(p2.generated_emails)} emails generated")
            yield emit(f"Session: {session_name}")
            yield emit("Pipeline complete!", "done")

        except Exception as exc:
            tb = traceback.format_exc()
            yield emit(f"ERROR: {exc}\n{tb}", "error")
        finally:
            _pipeline_running = False

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/emails/send-generic")
def send_generic_emails(
    body: SendGenericRequest,
    current_user: dict = Depends(require_admin),
):
    try:
        from send_email import load_cc_recipients, load_recipients, send_email_via_smtp
    except ImportError as exc:
        raise HTTPException(status_code=500, detail=f"send_email import failed: {exc}")

    try:
        recipients = load_recipients()
        cc_recipients = load_cc_recipients()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    if not recipients:
        raise HTTPException(
            status_code=400,
            detail="No recipients found in recipients.json",
        )

    settings = load_settings()
    store = _store()
    emails_to_send: list[dict] = []
    if body.day is not None:
        emails_to_send = store.get_emails_by_topic_day(body.session_id, body.day)
        if not emails_to_send:
            raise HTTPException(
                status_code=404,
                detail=f"No emails found for learning day {body.day} across tracks",
            )
    else:
        emails_to_send = store.get_emails_by_session(body.session_id)
        if not emails_to_send:
            raise HTTPException(status_code=404, detail="No emails found for session")

    sent = []
    errors = []
    for email in emails_to_send:
        for index, recipient in enumerate(recipients):
            try:
                send_email_via_smtp(
                    email,
                    [recipient],
                    settings=settings,
                    cc=cc_recipients if index == 0 else [],
                )
                store.log_send(
                    recipient_email=recipient,
                    send_type="generic",
                )
                sent.append({
                    "day": email["day"],
                    "topic_day": email.get("topic_day"),
                    "track_topic": email.get("track_topic", ""),
                    "recipient": recipient,
                    "subject": email.get("subject", ""),
                })
            except Exception as exc:
                errors.append({
                    "day": email["day"],
                    "topic_day": email.get("topic_day"),
                    "track_topic": email.get("track_topic", ""),
                    "recipient": recipient,
                    "error": str(exc),
                })
                store.log_send(
                    recipient_email=recipient,
                    send_type="generic",
                    error=str(exc),
                )

    if not sent and errors:
        raise HTTPException(
            status_code=502,
            detail={
                "message": "All email sends failed.",
                "errors": errors,
                "from_email": settings.smtp_from_email,
            },
        )

    delivered_to = sorted({item["recipient"] for item in sent})
    return {
        "sent": sent,
        "errors": errors,
        "recipients": recipients,
        "cc_recipients": cc_recipients,
        "from_email": settings.smtp_from_email,
        "delivered_to": delivered_to,
        "sent_count": len(sent),
        "error_count": len(errors),
    }


# ─── Schedule Email Endpoints ────────────────────────────────────────────


@router.post("/emails/schedule")
def create_schedule(
    body: ScheduleEmailRequest,
    current_user: dict = Depends(require_admin),
):
    """Create a scheduled email configuration."""
    store = _store()

    # Validate session exists and has emails
    session = store.get_session(body.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if store.count_generated_emails(body.session_id) == 0:
        raise HTTPException(status_code=400, detail="No emails generated for this session")

    # Validate day if specified (topic_day across all tracks)
    if body.day is not None:
        if body.day < 1:
            raise HTTPException(status_code=400, detail="Day must be a positive integer")
        if not store.get_emails_by_topic_day(body.session_id, body.day):
            raise HTTPException(
                status_code=404,
                detail=f"No emails found for learning day {body.day} across tracks",
            )

    # Validate days_of_week
    valid_days = {"mon", "tue", "wed", "thu", "fri"}
    requested_days = {d.strip().lower() for d in body.days_of_week.split(",") if d.strip()}
    if not requested_days or not requested_days.issubset(valid_days):
        raise HTTPException(
            status_code=400,
            detail=f"days_of_week must be a comma-separated subset of: {', '.join(sorted(valid_days))}",
        )

    # Validate send_time format
    try:
        parts = body.send_time.split(":")
        hour, minute = int(parts[0]), int(parts[1])
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError
    except (ValueError, IndexError):
        raise HTTPException(status_code=400, detail="send_time must be in HH:MM format (24-hour)")

    schedule = store.create_scheduled_email(
        session_id=body.session_id,
        day=body.day,
        days_of_week=",".join(sorted(requested_days)),
        send_time=body.send_time,
    )
    return schedule


@router.get("/emails/schedules")
def list_schedules(current_user: dict = Depends(require_admin)):
    """List all scheduled email configurations."""
    return _store().list_scheduled_emails()


@router.delete("/emails/schedules/{schedule_id}")
def delete_schedule(
    schedule_id: int,
    current_user: dict = Depends(require_admin),
):
    """Delete a scheduled email configuration."""
    deleted = _store().delete_scheduled_email(schedule_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Schedule not found")
    return {"deleted": True}


@router.get("/pipeline/status")
def pipeline_status(current_user: dict = Depends(require_admin)):
    return {"running": _pipeline_running}
