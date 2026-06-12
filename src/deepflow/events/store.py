"""EventStore — append-only event log for workflow execution.

Maps Delphi's DeepFlow.EventSourcing.* (Store / Instance / Replay / Types).

Phase 1: in-memory event store.
Phase 2: backed by SQLiteStateStore or PostgreSQL.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EventType(str, Enum):
    """Kinds of events that can be recorded."""

    WORKFLOW_CREATED = "workflow.created"
    WORKFLOW_STARTED = "workflow.started"
    WORKFLOW_COMPLETED = "workflow.completed"
    WORKFLOW_FAILED = "workflow.failed"
    WORKFLOW_CANCELLED = "workflow.cancelled"
    STEP_STARTED = "step.started"
    STEP_COMPLETED = "step.completed"
    STEP_FAILED = "step.failed"
    LLM_REQUEST = "llm.request"
    LLM_RESPONSE = "llm.response"
    LLM_ERROR = "llm.error"
    GUARD_PASSED = "guard.passed"
    GUARD_FAILED = "guard.failed"
    SEAL_CREATED = "seal.created"
    CONTRACT_REGISTERED = "contract.registered"
    ROLLBACK_TRIGGERED = "rollback.triggered"
    TOKEN_USED = "llm.token_used"


@dataclass
class Event:
    """One immutable event in the workflow execution log."""

    event_id: str
    event_type: EventType
    workflow_id: str
    step_id: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    source: str = "system"

    def as_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "workflow_id": self.workflow_id,
            "step_id": self.step_id,
            "data": self.data,
            "timestamp": self.timestamp,
            "source": self.source,
        }


class EventStore:
    """Append-only event log.

    Usage::

        store = EventStore()
        store.append(EventType.WORKFLOW_STARTED, "wf-1", data={"input": {...}})
        events = store.replay("wf-1")
        for e in events:
            print(e.event_type, e.data)
    """

    def __init__(self) -> None:
        self._events: list[Event] = []

    def append(
        self,
        event_type: EventType,
        workflow_id: str,
        *,
        step_id: str = "",
        data: dict[str, Any] | None = None,
        source: str = "system",
    ) -> Event:
        import uuid

        event = Event(
            event_id=str(uuid.uuid4()),
            event_type=event_type,
            workflow_id=workflow_id,
            step_id=step_id,
            data=data or {},
            source=source,
        )
        self._events.append(event)
        return event

    def replay(self, workflow_id: str) -> list[Event]:
        """Return all events for a workflow, in chronological order."""
        return [e for e in self._events if e.workflow_id == workflow_id]

    def all(self) -> list[Event]:
        return list(self._events)

    def __len__(self) -> int:
        return len(self._events)
