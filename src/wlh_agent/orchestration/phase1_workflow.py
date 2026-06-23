from dataclasses import dataclass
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

    async def extract_topics(
        self,
        docs_dir: Path | None = None,
    ) -> Phase1ExtractResult:

        # ----------------------------------------
        # Transcript Processing
        # ----------------------------------------

        self._record("transcript_processing", "started")

        source_dir = docs_dir or self.settings.docs_dir
        transcripts = self.transcript_agent.extract_from_folder(source_dir)

        self.artifact_store.write(
            "transcripts.json",
            transcripts,
        )

        self._record(
            "transcript_processing",
            "completed",
            {
                "transcript_count": len(transcripts)
            },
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
        )

    async def generate_plan(
        self,
        selected_topic: ExtractedTopic,
        focus_areas: list[str] | None = None,
    ) -> Phase1PlanResult:
        
        if focus_areas is None:
            focus_areas = []

        # ----------------------------------------
        # Learning Planning
        # ----------------------------------------

        self._record(
            "learning_planning",
            "started",
        )

        # We pass the single selected topic wrapped in a list to match the updated generate method signature
        # Alternatively, we already updated the generate method to take a list and grab the first element.
        learning_plan = await self.planner_agent.generate(
            [selected_topic],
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