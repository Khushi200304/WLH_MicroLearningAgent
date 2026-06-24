import logging

from dataclasses import dataclass

from wlh_agent.agents.knowledge_enrichment_agent import KnowledgeEnrichmentAgent
from wlh_agent.config import Settings
from wlh_agent.core.events import EventRecorder, LoggingEventRecorder, WorkflowEvent
from wlh_agent.core.storage import JsonArtifactStore
from wlh_agent.core.vector_store import PptVectorStore
from wlh_agent.schemas import EnrichedLearningPlan, ExtractedTopic, LearningPlan, TranscriptRecord

logger = logging.getLogger("wlh_agent.phase3_workflow")


@dataclass
class Phase3Result:
    enriched_plan: EnrichedLearningPlan


class Phase3Workflow:
    def __init__(
        self,
        settings: Settings,
        enrichment_agent: KnowledgeEnrichmentAgent | None = None,
        artifact_store: JsonArtifactStore | None = None,
        event_recorder: EventRecorder | None = None,
    ):
        self.settings = settings
        self.enrichment_agent = enrichment_agent or KnowledgeEnrichmentAgent(settings)
        self.artifact_store = artifact_store or JsonArtifactStore(settings.output_dir)
        self.event_recorder = event_recorder or LoggingEventRecorder()

    async def run(
        self,
        learning_plan: LearningPlan,
        transcript_text: str,
        transcripts: list[TranscriptRecord] | None = None,
        extracted_topics: list[ExtractedTopic] | None = None,
        vector_store: PptVectorStore | None = None,
        session_id: str = "",
    ) -> Phase3Result:
        self._record("knowledge_enrichment", "started")

        enriched_lessons = await self.enrichment_agent.enrich_all(
            learning_plan=learning_plan,
            transcript_text=transcript_text,
            transcripts=transcripts,
            extracted_topics=extracted_topics,
            vector_store=vector_store,
            session_id=session_id,
        )

        enriched_plan: EnrichedLearningPlan = {
            "theme": learning_plan.get("theme", ""),
            "selected_learning_topic": learning_plan.get("selected_learning_topic", ""),
            "min_learning_days": learning_plan.get(
                "min_learning_days", self.settings.min_learning_days
            ),
            "max_learning_days": learning_plan.get(
                "max_learning_days", self.settings.max_learning_days
            ),
            "track_count": learning_plan.get("track_count"),
            "total_lessons": learning_plan.get("total_lessons"),
            "topic_tracks": learning_plan.get("topic_tracks"),
            "speaker_day_count": learning_plan.get("speaker_day_count"),
            "daily_lessons": enriched_lessons,
        }

        self.artifact_store.write("enriched_learning_plan.json", enriched_plan)

        coverage = _summarize_enrichment_coverage(enriched_lessons)
        logger.info("Phase 3 enrichment coverage: %s", coverage)

        self._record("knowledge_enrichment", "completed", {
            "lesson_count": len(enriched_lessons),
            "total_resources": sum(
                len(l.get("real_resources", [])) for l in enriched_lessons
            ),
            "coverage": coverage,
        })
        return Phase3Result(enriched_plan=enriched_plan)

    def _record(self, stage, status, details=None):
        self.event_recorder.record(WorkflowEvent(
            workflow="phase3_knowledge_enrichment",
            stage=stage, status=status, details=details or {},
        ))


def _summarize_enrichment_coverage(enriched_lessons: list[dict]) -> dict:
    rows: list[dict] = []
    weak: list[dict] = []

    for lesson in enriched_lessons:
        deep_words = len((lesson.get("deep_content") or "").split())
        web_words = len((lesson.get("web_context") or "").split())
        excerpt_chars = len(lesson.get("transcript_excerpt") or "")
        resources = len(lesson.get("real_resources") or [])

        issues: list[str] = []
        if deep_words < 60:
            issues.append("thin_deep_content")
        if excerpt_chars < 200:
            issues.append("missing_transcript_excerpt")
        if resources and web_words < 25:
            issues.append("short_web_context")

        row = {
            "day": lesson.get("day"),
            "title": lesson.get("title", ""),
            "deep_words": deep_words,
            "web_words": web_words,
            "excerpt_chars": excerpt_chars,
            "resources": resources,
        }
        rows.append(row)
        if issues:
            weak.append({**row, "issues": issues})

    return {
        "lessons": rows,
        "weak_lesson_count": len(weak),
        "weak_lessons": weak,
    }
