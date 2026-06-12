"""WorkflowInstance, WorkflowSnapshot — workflow state persistence.

Maps Delphi's TWorkflowInstanceStatus, TWorkflowInstance, TWorkflowSnapshot.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class InstanceStatus(str, Enum):
    CREATED = "created"
    RUNNING = "running"
    PAUSED = "paused"
    WAITING = "waiting"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class WorkflowInstance:
    """The runtime state of one workflow execution."""

    instance_id: str
    workflow_id: str
    workflow_version: str = "1.0"
    status: InstanceStatus = InstanceStatus.CREATED
    current_step_id: str = ""
    current_step_index: int = 0
    input: dict[str, Any] = field(default_factory=dict)
    output: dict[str, Any] = field(default_factory=dict)
    error_code: str = ""
    error_message: str = ""
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    completed_at: float = 0.0
    user_id: str = ""
    correlation_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "instance_id": self.instance_id,
            "workflow_id": self.workflow_id,
            "workflow_version": self.workflow_version,
            "status": self.status.value,
            "current_step_id": self.current_step_id,
            "current_step_index": self.current_step_index,
            "input": self.input,
            "output": self.output,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
            "user_id": self.user_id,
            "correlation_id": self.correlation_id,
            "metadata": self.metadata,
        }


@dataclass
class WorkflowSnapshot:
    """A checkpoint of workflow state at a specific execution point."""

    instance_id: str
    version: int = 1
    step_id: str = ""
    step_index: int = 0
    context_snapshot: dict[str, Any] = field(default_factory=dict)
    cursor_snapshot: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "instance_id": self.instance_id,
            "version": self.version,
            "step_id": self.step_id,
            "step_index": self.step_index,
            "context_snapshot": self.context_snapshot,
            "cursor_snapshot": self.cursor_snapshot,
            "created_at": self.created_at,
        }
