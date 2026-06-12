"""DeepFlow — ODD-min AI Workflow Engine.

Public API (Phase 1):

    from deepflow import (
        # ODD-min 5-field ABI
        Contract, ValidationResult, EvidenceRecord,
        EvidenceBundle, Seal, RollbackSpec,
        # Workflow
        WorkflowDefinition, Workflow, WorkflowResult,
        # LLM
        LLMAdapter, OpenAIAdapter, ClaudeAdapter,
        # Guard
        GuardEngine,
    )

    contract = Contract(name="summary", schema={"text": str})
    wf = Workflow("my_wf")
    result = wf.run({"text": "..."}, llm=LLMAdapter.openai(...))
"""

from __future__ import annotations

__version__ = "0.1.0"

# ---- ODD-min 5-field ABI ----
from deepflow.types.contract import Contract, ContractField, MustNotChange
from deepflow.types.validation import ValidationResult, ValidationStatus
from deepflow.types.evidence import EvidenceRecord, EvidenceBundle
from deepflow.types.seal import Seal, SealStatus
from deepflow.types.rollback import RollbackSpec, RecallRecord, RollbackStatus

# ---- Workflow (public API) ----
from deepflow.workflow._workflow import Workflow

# ---- Workflow internals ----
from deepflow.workflow.definition import (
    ActionDefinition,
    ActionType,
    ConditionExpression,
    ConditionOperator,
    FailureStrategy,
    LoopMode,
    RetryPolicy,
    StepType,
    WaitStrategy,
    WorkflowDefinition,
    WorkflowStep,
)
from deepflow.workflow.context import Scope, WorkflowContext
from deepflow.workflow.executor import StepResult, WorkflowExecutor, WorkflowResult
from deepflow.workflow.state import InstanceStatus, WorkflowInstance
from deepflow.workflow.errors import DeepFlowError, StepError, WorkflowError

# ---- LLM ----
from deepflow.llm.adapter import LLMAdapter, OpenAIAdapter, ClaudeAdapter

# ---- Guard ----
from deepflow.guard.engine import GuardEngine
from deepflow.guard.sanitizer import ExpressionSanitizer

# ---- Events ----
from deepflow.events.store import EventStore, Event, EventType

# ---- Security ----
from deepflow.security.audit import AuditLogger, AuditRecord, AuditAction, AuditSeverity

# ---- Storage (lazy — aiosqlite is an optional dep) ----
def __getattr__(name: str) -> object:  # noqa: N807
    if name == "SQLiteStateStore":
        from deepflow.storage.sqlite import SQLiteStateStore
        return SQLiteStateStore
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = [
    # version
    "__version__",
    # ODD-min ABI
    "Contract", "ContractField", "MustNotChange",
    "ValidationResult", "ValidationStatus",
    "EvidenceRecord", "EvidenceBundle",
    "Seal", "SealStatus",
    "RollbackSpec", "RecallRecord", "RollbackStatus",
    # Workflow (public)
    "Workflow",
    # Workflow state
    "WorkflowInstance", "InstanceStatus",
    # Workflow internals
    "WorkflowDefinition", "WorkflowStep", "ActionDefinition",
    "WorkflowContext", "WorkflowExecutor", "WorkflowResult",
    "StepResult",
    "StepType", "ActionType", "ConditionOperator",
    "FailureStrategy", "LoopMode", "WaitStrategy", "RetryPolicy",
    "Scope",
    # LLM
    "LLMAdapter", "OpenAIAdapter", "ClaudeAdapter",
    # Guard
    "GuardEngine", "ExpressionSanitizer",
    # Storage
    "SQLiteStateStore",
    # Events
    "EventStore", "Event", "EventType",
    # Security
    "AuditLogger", "AuditRecord", "AuditAction", "AuditSeverity",
    # Errors
    "DeepFlowError", "StepError", "WorkflowError",
]
