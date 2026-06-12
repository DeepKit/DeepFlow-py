"""RollbackSpec / RecallRecord — ODD-min field 5.

Defines how to roll back a sealed artifact and records when a recall
was actually executed.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class RollbackStatus(str, Enum):
    """Lifecycle states of a rollback plan."""

    READY = "ready"          # rollback plan exists, not triggered
    TRIGGERED = "triggered"  # rollback is in progress
    COMPLETED = "completed"  # rollback succeeded
    FAILED = "failed"        # rollback could not be completed


@dataclass
class RollbackSpec:
    """ODD-min ``rollback-recall`` — the plan for undoing a sealed artifact.

    A RollbackSpec answers: if this artifact needs to be taken back,
    what exactly do we do?

    Attributes:
        seal_id: Which sealed artifact this rollback plan targets.
        trigger_condition: Human-readable description of what triggers rollback.
        rollback_to_seal_id: Which previous good state to restore (another seal_id).
        steps: Ordered list of actions to execute (e.g. revert DB, notify users).
        max_age_seconds: How long this rollback plan is valid.
        created_at: When this spec was created.
        status: Current rollback plan status.
        metadata: Free-form context.
    """

    seal_id: str
    rollback_to_seal_id: str
    trigger_condition: str = ""
    steps: list[str] = field(default_factory=list)
    max_age_seconds: int = 86400  # 24 hours default
    created_at: float = field(default_factory=time.time)
    status: RollbackStatus = RollbackStatus.READY
    metadata: dict[str, Any] = field(default_factory=dict)

    def is_expired(self) -> bool:
        return (time.time() - self.created_at) > self.max_age_seconds

    def as_dict(self) -> dict[str, Any]:
        return {
            "seal_id": self.seal_id,
            "rollback_to_seal_id": self.rollback_to_seal_id,
            "trigger_condition": self.trigger_condition,
            "steps": list(self.steps),
            "max_age_seconds": self.max_age_seconds,
            "created_at": self.created_at,
            "status": self.status.value,
            "is_expired": self.is_expired(),
            "metadata": self.metadata,
        }


@dataclass
class RecallRecord:
    """An executed rollback / recall event.

    When a sealed artifact is actually withdrawn, this records:
    who triggered it, when, what was rolled back to, and the outcome.

    Attributes:
        original_seal_id: The seal that is being recalled.
        rolled_back_to_seal_id: The seal we restored to.
        triggered_by: Who triggered the recall ("human:alice", "system", etc.).
        triggered_at: Unix timestamp.
        status: COMPLETED / FAILED.
        reason: Why the recall was triggered.
        steps_completed: Which rollback steps succeeded.
        steps_failed: Which rollback steps failed.
        metadata: Free-form context.
    """

    original_seal_id: str
    rolled_back_to_seal_id: str
    triggered_by: str = "system"
    triggered_at: float = field(default_factory=time.time)
    status: RollbackStatus = RollbackStatus.COMPLETED
    reason: str = ""
    steps_completed: list[str] = field(default_factory=list)
    steps_failed: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "original_seal_id": self.original_seal_id,
            "rolled_back_to_seal_id": self.rolled_back_to_seal_id,
            "triggered_by": self.triggered_by,
            "triggered_at": self.triggered_at,
            "status": self.status.value,
            "reason": self.reason,
            "steps_completed": list(self.steps_completed),
            "steps_failed": list(self.steps_failed),
            "metadata": self.metadata,
        }
