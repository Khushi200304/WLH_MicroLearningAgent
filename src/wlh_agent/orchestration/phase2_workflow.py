from dataclasses import dataclass
from uuid import uuid4

from wlh_agent.agents.email_generation_agent import EmailGenerationAgent
from wlh_agent.config import Settings
from wlh_agent.core.events import EventRecorder, LoggingEventRecorder, WorkflowEvent
from wlh_agent.core.storage import JsonArtifactStore
from wlh_agent.db.sqlite_store import SQLiteStore
from wlh_agent.schemas import GeneratedEmail, LearningPlan, ensure_list_of_dicts


@dataclass
class Phase2Result:
    session_id: str
    generated_emails: list[GeneratedEmail]


class Phase2Workflow:
    def __init__(
        self,
        settings: Settings,
        email_agent: EmailGenerationAgent | None = None,
        artifact_store: JsonArtifactStore | None = None,
        sqlite_store: SQLiteStore | None = None,
        event_recorder: EventRecorder | None = None,
    ):
        self.settings = settings
        self.email_agent = email_agent or EmailGenerationAgent(settings)
        self.artifact_store = artifact_store or JsonArtifactStore(settings.output_dir)
        self.sqlite_store = sqlite_store or SQLiteStore(settings.database_file)
        self.event_recorder = event_recorder or LoggingEventRecorder()

    async def run(
        self,
        learning_plan: LearningPlan,
        session_id: str | None = None,
    ) -> Phase2Result:
        session_id = session_id or str(uuid4())
        lessons = ensure_list_of_dicts(
            learning_plan.get("daily_lessons", []),
            "daily_lessons",
        )
        expected = int(learning_plan.get("total_lessons") or 0)
        if expected and len(lessons) != expected:
            raise ValueError(
                f"Expected {expected} daily lessons across all topic tracks, "
                f"got {len(lessons)}."
            )
        if not lessons:
            raise ValueError("Learning plan has no daily lessons.")
        for lesson in lessons:
            track_len = int(lesson.get("total_days", 0))
            if not (
                self.settings.min_learning_days
                <= track_len
                <= self.settings.max_learning_days
            ):
                raise ValueError(
                    f"Track '{lesson.get('track_topic', '')}' has invalid length "
                    f"{track_len}; must be "
                    f"{self.settings.min_learning_days}–"
                    f"{self.settings.max_learning_days}."
                )

        self._record("email_generation", "started", {"session_id": session_id})
        generated_emails = await self.email_agent.generate_many(lessons)
        for email in generated_emails:
            email["session_id"] = session_id

        self.artifact_store.write("generated_emails.json", generated_emails)
        self.sqlite_store.save_generated_emails(session_id, generated_emails)
        self._record(
            "email_generation",
            "completed",
            {"session_id": session_id, "email_count": len(generated_emails)},
        )

        return Phase2Result(
            session_id=session_id,
            generated_emails=generated_emails,
        )

    def _record(
        self,
        stage: str,
        status: str,
        details: dict | None = None,
    ) -> None:
        self.event_recorder.record(
            WorkflowEvent(
                workflow="phase2_learning_content_generation",
                stage=stage,
                status=status,
                details=details or {},
            )
        )
