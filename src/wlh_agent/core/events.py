import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol


@dataclass(frozen=True)
class WorkflowEvent:
    workflow: str
    stage: str
    status: str
    details: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class EventRecorder(Protocol):
    def record(self, event: WorkflowEvent) -> None:
        ...


class LoggingEventRecorder:
    def __init__(self):
        self.logger = logging.getLogger("wlh_agent.events")

    def record(self, event: WorkflowEvent) -> None:
        self.logger.info(
            "workflow=%s stage=%s status=%s details=%s",
            event.workflow,
            event.stage,
            event.status,
            event.details,
        )

