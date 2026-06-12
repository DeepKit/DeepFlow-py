"""AuditLogger — maps workflow events to structured audit records.

Phase 1: in-memory audit log.
Phase 2: persists to SQLiteStateStore / PostgreSQL.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class AuditSeverity(str, Enum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AuditAction(str, Enum):
    WORKFLOW_CREATED = "workflow.created"
    WORKFLOW_STARTED = "workflow.started"
    WORKFLOW_COMPLETED = "workflow.completed"
    WORKFLOW_FAILED = "workflow.failed"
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


@dataclass
class AuditRecord:
    """One structured audit entry."""

    action: AuditAction
    workflow_id: str
    severity: AuditSeverity = AuditSeverity.INFO
    step_id: str = ""
    actor: str = "system"  # who/what triggered this
    details: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    def as_dict(self) -> dict[str, Any]:
        return {
            "action": self.action.value,
            "workflow_id": self.workflow_id,
            "severity": self.severity.value,
            "step_id": self.step_id,
            "actor": self.actor,
            "details": self.details,
            "timestamp": self.timestamp,
        }


class AuditLogger:
    """Collects audit records for a workflow run.

    In Phase 1, records are kept in memory.  Phase 2 will persist them
    via SQLiteStateStore or PostgreSQL.

    Usage::

        audit = AuditLogger("wf-001")
        audit.log(AuditAction.WORKFLOW_STARTED, details={"input": {...}})
        audit.log(AuditAction.STEP_COMPLETED, step_id="s1", details={"output": "..."})
        records = audit.records
    """

    def __init__(self, workflow_id: str) -> None:
        self.workflow_id = workflow_id
        self._records: list[AuditRecord] = []

    def log(
        self,
        action: AuditAction,
        *,
        step_id: str = "",
        severity: AuditSeverity = AuditSeverity.INFO,
        actor: str = "system",
        **details: Any,
    ) -> AuditRecord:
        rec = AuditRecord(
            action=action,
            workflow_id=self.workflow_id,
            severity=severity,
            step_id=step_id,
            actor=actor,
            details=details,
        )
        self._records.append(rec)
        return rec

    @property
    def records(self) -> list[AuditRecord]:
        return list(self._records)

    def __len__(self) -> int:
        return len(self._records)
