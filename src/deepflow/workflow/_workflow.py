"""User-facing Workflow class — the public entry point.

Usage::

    from deepflow import Workflow, Contract, LLMAdapter

    contract = Contract(name="summary", schema={"text": str})

    wf = Workflow("summarize")
    wf.add_step("call_llm", action="llm", prompt="Summarize: {{input.text}}")
    wf.add_step("validate", guard=contract)
    wf.add_step("seal", seal=True)

    result = wf.run({"text": "..."}, llm=LLMAdapter.openai(api_key="..."))
"""

from __future__ import annotations

from typing import Any

from deepflow.guard.engine import GuardEngine
from deepflow.llm.adapter import LLMAdapter
from deepflow.types.contract import Contract
from deepflow.types.evidence import EvidenceBundle
from deepflow.types.seal import Seal, SealStatus
from deepflow.workflow.definition import (
    ActionDefinition,
    ActionType,
    WorkflowDefinition,
    WorkflowStep,
)
from deepflow.workflow.executor import WorkflowExecutor, WorkflowResult
from deepflow.workflow.state import WorkflowInstance


class Workflow:
    """High-level workflow builder and runner.

    This is the primary public API. It wraps WorkflowDefinition +
    WorkflowExecutor with sensible defaults so users can build workflows
    with method chaining.
    """

    def __init__(self, workflow_id: str, *, version: str = "1.0") -> None:
        self._def = WorkflowDefinition(workflow_id=workflow_id, version=version)
        self._guard = GuardEngine()
        self._seal_store: dict[str, Seal] = {}
        self._evidence: EvidenceBundle | None = None

    # ------------------------------------------------------------------
    # Builder API
    # ------------------------------------------------------------------

    def add_step(
        self,
        step_id: str,
        *,
        action: str = "log",
        kind: str = "action",
        prompt: str = "",
        message: str = "",
        guard: Contract | str | None = None,
        seal: bool = False,
        assign_to: str = "",
        assign_value: Any = None,
        retry: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Workflow:
        """Add a step to this workflow.

        Parameters:
            step_id: Unique step name.
            action: One of llm / guard / seal / assign / log / skill / http / script.
            prompt: LLM prompt template (uses ``{{ path }}`` syntax).
            message: Log message.
            guard: Contract or contract name — run validation after this step.
            seal: If True, seal the current output after this step.
            assign_to: Variable path to assign a value to.
            assign_value: Value to assign.
            retry: RetryPolicy dict.
            **kwargs: Forwarded to ActionDefinition.
        """
        # Resolve guard contract name
        contract_name = ""
        if isinstance(guard, Contract):
            contract_name = guard.name
            self._guard.register(guard)
        elif isinstance(guard, str):
            contract_name = guard

        # Infer action type from semantic kwargs if not explicitly set
        inferred_action = action
        if guard and action == "log":
            inferred_action = "guard"
        if seal and action == "log":
            inferred_action = "seal"
        if (assign_to or assign_value is not None) and action == "log":
            inferred_action = "assign"

        action_def = ActionDefinition(
            type=ActionType(inferred_action),
            prompt=prompt,
            message=message,
            contract_name=contract_name,
            assign_to=assign_to,
            assign_value=assign_value,
            **{k: v for k, v in kwargs.items() if k in ActionDefinition.__dataclass_fields__},
        )
        from deepflow.workflow.definition import StepType as _StepType
        step = WorkflowStep(
            id=step_id,
            type=_StepType(kind),   # kind is the str parameter (default "action")
            action=action_def,
            retry=RetryPolicy.from_dict(retry) if retry else None,
        )
        self._def.steps.append(step)
        return self

    def describe(self, description: str) -> Workflow:
        self._def.description = description
        return self

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def run(
        self,
        initial_input: dict[str, Any],
        *,
        llm: LLMAdapter | None = None,
        workflow_id: str | None = None,
        user_id: str = "",
    ) -> WorkflowResult:
        """Execute the workflow and return the result."""
        wf_id = workflow_id or self._def.workflow_id

        # Build a simple in-memory seal store
        seal_store = _SimpleSealStore(self._seal_store)

        executor = WorkflowExecutor(
            self._def,
            llm_adapter=llm,
            guard_engine=self._guard,
            seal_store=seal_store,
        )
        return executor.run(
            initial_input,
            workflow_id=wf_id,
            user_id=user_id,
        )

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    @property
    def definition(self) -> WorkflowDefinition:
        return self._def

    def to_json(self, *, indent: int = 2) -> str:
        return self._def.to_json(indent=indent)

    def __repr__(self) -> str:
        return f"Workflow(id={self._def.workflow_id!r}, steps={len(self._def.steps)})"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def step_type(raw: str) -> Any:
    """Convert a string like 'action', 'condition', 'loop' to StepType."""
    mapping = {
        "action": "action",
        "condition": "condition",
        "loop": "loop",
        "parallel": "parallel",
        "sub_workflow": "sub_workflow",
        "wait": "wait",
        "end": "end",
    }
    val = mapping.get(raw.lower(), "action")
    # Import here to avoid circular
    from deepflow.workflow.definition import StepType
    return StepType(val)


class _SimpleSealStore:
    """In-memory seal store (Phase 1). Replaced by DB store in Phase 2."""

    def __init__(self, backing: dict[str, Seal]) -> None:
        self._store = backing

    def seal(
        self,
        artifact: dict[str, Any],
        *,
        ctx: Any,
        step_id: str,
        contract_id: str = "",
        validation_status: str = "pass",
    ) -> Seal:
        import hashlib
        import json

        artifact_hash = hashlib.sha256(
            json.dumps(artifact, sort_keys=True, default=str).encode()
        ).hexdigest()

        evidence_hash = hashlib.sha256(
            json.dumps(ctx.snapshot(), sort_keys=True, default=str).encode()
        ).hexdigest()

        seal = Seal(
            artifact_hash=artifact_hash,
            evidence_hash=evidence_hash,
            contract_id=contract_id,
            validation_status=validation_status,
            sealed_by="system",
            status=SealStatus.SEALED,
        )
        self._store[seal.seal_id] = seal
        return seal
