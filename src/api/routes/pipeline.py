"""Pipeline routes: trigger the Phase 1→3 pipeline and stream progress."""
import asyncio
import json
import traceback
from typing import AsyncGenerator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from api.auth import get_current_user
from wlh_agent.config import load_settings

router = APIRouter(prefix="/api/pipeline", tags=["pipeline"])

# Simple in-memory state (single-server demo)
_pipeline_running = False


@router.get("/status")
def pipeline_status(current_user: dict = Depends(get_current_user)):
    return {"running": _pipeline_running}


@router.post("/run")
def run_pipeline(
    focus_areas: list[str] = None,
    current_user: dict = Depends(get_current_user),
):
    """
    Trigger the full Phase 1→3 pipeline.
    Returns a Server-Sent Events stream of progress messages.
    focus_areas: optional list of topic focus areas; defaults to empty list.
    """
    global _pipeline_running

    if _pipeline_running:
        return {"error": "Pipeline is already running"}, 409

    focus_areas = focus_areas or []

    async def event_stream() -> AsyncGenerator[str, None]:
        global _pipeline_running
        _pipeline_running = True

        def emit(msg: str, event: str = "message") -> str:
            return f"event: {event}\ndata: {json.dumps({'message': msg})}\n\n"

        try:
            yield emit("Pipeline started…", "start")
            settings = load_settings()

            # Phase 1 — transcript + topic + planning
            yield emit("Phase 1: Processing transcripts…")
            from wlh_agent.orchestration.phase1_workflow import Phase1Workflow

            # Patch the input() call so we can pass focus_areas programmatically
            import builtins
            original_input = builtins.input
            _focus_iter = iter(focus_areas + [""])  # empty string = end of input

            def _mock_input(prompt=""):
                try:
                    return next(_focus_iter)
                except StopIteration:
                    return ""

            builtins.input = _mock_input
            try:
                p1 = await Phase1Workflow(settings).run()
            finally:
                builtins.input = original_input

            yield emit(f"Phase 1 done: {len(p1.transcripts)} transcripts, {len(p1.learning_plan.get('daily_lessons', []))} lessons")

            # Phase 3 — knowledge enrichment
            yield emit("Phase 3: Enriching lessons with web content…")
            from wlh_agent.orchestration.phase3_workflow import Phase3Workflow

            p3 = await Phase3Workflow(settings).run(
                learning_plan=p1.learning_plan,
                transcript_text=p1.raw_transcript,
                transcripts=p1.transcripts,
                extracted_topics=p1.extracted_topics,
            )
            yield emit(f"Phase 3 done: {len(p3.enriched_plan['daily_lessons'])} enriched lessons")

            # Phase 2 — email generation
            yield emit("Phase 2: Generating emails…")
            from wlh_agent.orchestration.phase2_workflow import Phase2Workflow

            p2 = await Phase2Workflow(settings).run(p3.enriched_plan)
            yield emit(f"Phase 2 done: {len(p2.generated_emails)} emails generated")
            yield emit(f"Session ID: {p2.session_id}")
            yield emit("Pipeline complete!", "done")

        except Exception as exc:
            tb = traceback.format_exc()
            yield emit(f"ERROR: {exc}\n{tb}", "error")
        finally:
            _pipeline_running = False

    return StreamingResponse(event_stream(), media_type="text/event-stream")
