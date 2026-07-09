from dataclasses import dataclass, field
import logging
from pathlib import Path

from wlh_agent.agents.learning_planner_agent import LearningPlannerAgent
from wlh_agent.agents.topic_extraction_agent import TopicExtractionAgent
from wlh_agent.agents.transcript_processing_agent import TranscriptProcessingAgent
from wlh_agent.config import Settings
from wlh_agent.core.events import (
    EventRecorder,
    LoggingEventRecorder,
    WorkflowEvent,
)
from wlh_agent.core.storage import JsonArtifactStore
from wlh_agent.core.vector_store import try_create_ppt_vector_store
from wlh_agent.schemas import (
    ExtractedTopic,
    LearningPlan,
    TranscriptRecord,
)


@dataclass
class Phase1ExtractResult:
    transcripts: list[TranscriptRecord]
    extracted_topics: list[ExtractedTopic]
    raw_transcript: str
    session_id: str = ""
    ppt_records: list[dict] = field(default_factory=list)


@dataclass
class Phase1PlanResult:
    learning_plan: LearningPlan


class Phase1Workflow:
    def __init__(
        self,
        settings: Settings,
        transcript_agent: TranscriptProcessingAgent | None = None,
        topic_agent: TopicExtractionAgent | None = None,
        planner_agent: LearningPlannerAgent | None = None,
        artifact_store: JsonArtifactStore | None = None,
        event_recorder: EventRecorder | None = None,
    ):
        self.settings = settings
        self.transcript_agent = (
            transcript_agent or TranscriptProcessingAgent()
        )
        self.topic_agent = (
            topic_agent or TopicExtractionAgent(settings)
        )
        self.planner_agent = (
            planner_agent or LearningPlannerAgent(settings)
        )
        self.artifact_store = (
            artifact_store or JsonArtifactStore(settings.output_dir)
        )
        self.event_recorder = (
            event_recorder or LoggingEventRecorder()
        )
        self.logger = logging.getLogger("wlh_agent.phase1_workflow")

    async def extract_topics(
        self,
        docs_dir: Path | None = None,
        session_id: str = "",
    ) -> Phase1ExtractResult:

        # ----------------------------------------
        # Transcript Processing
        # ----------------------------------------

        self._record("transcript_processing", "started")

        source_dir = docs_dir or self.settings.docs_dir
        transcripts, ppt_records = self.transcript_agent.extract_from_folder(source_dir)

        self.artifact_store.write(
            "transcripts.json",
            transcripts,
        )

        self._record(
            "transcript_processing",
            "completed",
            {
                "transcript_count": len(transcripts),
                "ppt_count": len(ppt_records),
            },
        )

        if session_id and ppt_records:
            vector_store = try_create_ppt_vector_store(self.settings.chroma_persist_dir)
            if vector_store:
                vector_store.delete_session(session_id)
                for record in ppt_records:
                    count = vector_store.ingest_slides(
                        session_id=session_id,
                        topic_title=record["topic_title"],
                        slides_text=record["slides_text"],
                    )
                    self.logger.info(
                        "Ingested %d PPT slide chunks for %s (topic: %s)",
                        count,
                        record["file_name"],
                        record["topic_title"],
                    )

        # ----------------------------------------
        # Topic Extraction
        # ----------------------------------------

        self._record("topic_extraction", "started")

        extracted_topics = await self.topic_agent.extract_many(
            transcripts
        )

        self.artifact_store.write(
            "extracted_topics.json",
            extracted_topics,
        )

        self._record(
            "topic_extraction",
            "completed",
            {
                "topic_count": len(extracted_topics)
            },
        )

        # ----------------------------------------
        # Raw Transcript Aggregation
        # ----------------------------------------

        raw_transcript = "\n\n".join(
            t.get("transcript", "")
            for t in transcripts
        )

        return Phase1ExtractResult(
            transcripts=transcripts,
            extracted_topics=extracted_topics,
            raw_transcript=raw_transcript,
            session_id=session_id,
            ppt_records=ppt_records,
        )

    async def generate_plan(
        self,
        selected_topics: list[ExtractedTopic],
        focus_areas: list[str] | None = None,
    ) -> Phase1PlanResult:

        if not selected_topics:
            raise ValueError("No topics selected for plan generation.")

        if focus_areas is None:
            focus_areas = []

        # ----------------------------------------
        # Learning Planning
        # ----------------------------------------

        self._record(
            "learning_planning",
            "started",
        )

        learning_plan = await self.planner_agent.generate(
            selected_topics,
            focus_areas,
        )

        self.artifact_store.write(
            "micro_learning.json",
            learning_plan,
        )

        self._record(
            "learning_planning",
            "completed",
            {
                "lesson_count": len(
                    learning_plan.get(
                        "daily_lessons",
                        [],
                    )
                ),
                "track_count": learning_plan.get("track_count", 1),
                "focus_area_count": len(
                    focus_areas
                ),
            },
        )

        return Phase1PlanResult(
            learning_plan=learning_plan,
        )

    def _record(
        self,
        stage: str,
        status: str,
        details: dict | None = None,
    ) -> None:

        self.event_recorder.record(
            WorkflowEvent(
                workflow="phase1_core_intelligence",
                stage=stage,
                status=status,
                details=details or {},
            )
        )