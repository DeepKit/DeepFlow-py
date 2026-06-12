"""WorkflowDefinition, Step, Action — workflow structure.

Maps Delphi DeepFlow.Workflow.Definition (TStepType, TActionType,
TConditionOperator, TRetryPolicy, etc.) to Python dataclasses.

Workflow JSON schema (compatible with Delphi version):
  {
    "id": "wf-001",
    "version": "1.0",
    "steps": [
      {
        "id": "s1",
        "type": "action",
        "action": {"type": "llm", "prompt": "..."},
        "retry": {"max_retries": 3, "backoff": "exponential"}
      },
      {
        "id": "s2",
        "type": "condition",
        "condition": {"left": "{{status}}", "op": "eq", "right": "ok"},
        "branches": {
          "then": [{"id": "s3", ...}],
          "else": [{"id": "s4", ...}]
        }
      }
    ]
  }
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class StepType(str, Enum):
    ACTION = "action"
    CONDITION = "condition"
    LOOP = "loop"
    PARALLEL = "parallel"
    SUB_WORKFLOW = "sub_workflow"
    WAIT = "wait"
    END = "end"


class ActionType(str, Enum):
    SKILL = "skill"
    LLM = "llm"
    GUARD = "guard"
    LOG = "log"
    ASSIGN = "assign"
    HTTP = "http"
    SCRIPT = "script"
    SEAL = "seal"


class LoopMode(str, Enum):
    FOR_EACH = "for_each"
    WHILE = "while"
    REPEAT = "repeat"


class WaitStrategy(str, Enum):
    ALL = "all"  # wait for all parallel branches
    ANY = "any"  # proceed when any branch completes
    N = "n"  # wait for N branches


class FailureStrategy(str, Enum):
    FAIL_FAST = "fail_fast"
    CONTINUE = "continue"
    ROLLBACK = "rollback"


class ConditionOperator(str, Enum):
    EQ = "eq"
    NE = "ne"
    GT = "gt"
    LT = "lt"
    GE = "ge"
    LE = "le"
    CONTAINS = "contains"
    STARTS_WITH = "starts_with"
    ENDS_WITH = "ends_with"
    MATCHES = "matches"
    IS_EMPTY = "is_empty"
    IS_NOT_EMPTY = "is_not_empty"
    IN = "in"
    AND = "and"
    OR = "or"
    NOT = "not"


@dataclass
class RetryPolicy:
    """Retry configuration for a step."""

    max_retries: int = 3
    backoff: str = "exponential"  # 'fixed' | 'linear' | 'exponential'
    base_delay_ms: int = 1000
    max_delay_ms: int = 30000
    retryable_errors: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> RetryPolicy:
        return cls(
            max_retries=d.get("max_retries", 3),
            backoff=d.get("backoff", "exponential"),
            base_delay_ms=d.get("base_delay_ms", 1000),
            max_delay_ms=d.get("max_delay_ms", 30000),
            retryable_errors=d.get("retryable_errors", []),
        )


@dataclass
class ConditionExpression:
    """A condition with operator, left/right operands, and optional sub-conditions."""

    operator: ConditionOperator
    left: str = ""
    right: str = ""
    sub_conditions: list[ConditionExpression] = field(default_factory=list)

    def evaluate(self, context: dict[str, Any]) -> bool:
        """Evaluate this condition against a context dict (simplified)."""
        left_val = self._resolve(self.left, context)
        right_val = self._resolve(self.right, context)

        match self.operator:
            case ConditionOperator.EQ:
                return left_val == right_val
            case ConditionOperator.NE:
                return left_val != right_val
            case ConditionOperator.GT:
                return left_val > right_val
            case ConditionOperator.LT:
                return left_val < right_val
            case ConditionOperator.GE:
                return left_val >= right_val
            case ConditionOperator.LE:
                return left_val <= right_val
            case ConditionOperator.CONTAINS:
                return right_val in left_val
            case ConditionOperator.IS_EMPTY:
                return not left_val
            case ConditionOperator.IS_NOT_EMPTY:
                return bool(left_val)
            case _:
                raise NotImplementedError(
                    f"Operator {self.operator.value} not yet implemented in ConditionExpression"
                )

    @staticmethod
    def _resolve(expr: str, ctx: dict[str, Any]) -> Any:
        """Resolve a `{{ path.to.key }}` template expression against context."""
        expr = expr.strip()
        if expr.startswith("{{") and expr.endswith("}}"):
            path = expr[2:-2].strip().lstrip(".")
            keys = path.split(".")
            val: Any = ctx
            for k in keys:
                if isinstance(val, dict):
                    val = val.get(k)
                else:
                    val = None
                if val is None:
                    break
            return val
        # Try to parse as literal
        try:
            return json.loads(expr)
        except (json.JSONDecodeError, TypeError):
            return expr

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ConditionExpression:
        subs = [ConditionExpression.from_dict(s) for s in d.get("sub_conditions", [])]
        return cls(
            operator=ConditionOperator(d["op"]),
            left=d.get("left", ""),
            right=d.get("right", ""),
            sub_conditions=subs,
        )


@dataclass
class ActionDefinition:
    """What a step actually does."""

    type: ActionType = ActionType.LOG
    # LLM-specific
    prompt: str = ""
    model: str = ""
    temperature: float = 0.7
    # Skill-specific
    skill_name: str = ""
    skill_params: dict[str, Any] = field(default_factory=dict)
    # Guard-specific
    contract_name: str = ""
    # HTTP-specific
    url: str = ""
    method: str = "GET"
    headers: dict[str, str] = field(default_factory=dict)
    body: Any = None
    # Assign-specific
    assign_to: str = ""
    assign_value: Any = None
    # Log-specific
    message: str = ""
    level: str = "info"
    # Script-specific
    script: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ActionDefinition:
        return cls(
            type=ActionType(d.get("type", "log")),
            prompt=d.get("prompt", ""),
            model=d.get("model", ""),
            temperature=d.get("temperature", 0.7),
            skill_name=d.get("skill_name", ""),
            skill_params=d.get("skill_params", {}),
            contract_name=d.get("contract_name", ""),
            url=d.get("url", ""),
            method=d.get("method", "GET"),
            headers=d.get("headers", {}),
            body=d.get("body"),
            assign_to=d.get("assign_to", ""),
            assign_value=d.get("assign_value"),
            message=d.get("message", ""),
            level=d.get("level", "info"),
            script=d.get("script", ""),
        )


@dataclass
class WorkflowStep:
    """One step in a workflow."""

    id: str
    type: StepType = StepType.ACTION
    action: ActionDefinition = field(default_factory=ActionDefinition)
    retry: RetryPolicy | None = None
    on_failure: FailureStrategy = FailureStrategy.FAIL_FAST
    # Condition-specific
    condition: ConditionExpression | None = None
    branches: dict[str, list[WorkflowStep]] = field(default_factory=dict)
    # Loop-specific
    loop_mode: LoopMode | None = None
    loop_collection: str = ""  # dot-path into context
    loop_max: int = 100
    # Parallel-specific
    parallel_branches: list[list[WorkflowStep]] = field(default_factory=list)
    wait_strategy: WaitStrategy = WaitStrategy.ALL
    # Sub-workflow-specific
    sub_workflow_id: str = ""
    # Wait-specific
    wait_for: str = ""  # event name to wait for
    wait_timeout_seconds: int = 300
    # Meta
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> WorkflowStep:
        action = ActionDefinition.from_dict(d.get("action", {}))
        retry = RetryPolicy.from_dict(d["retry"]) if "retry" in d else None
        condition = ConditionExpression.from_dict(d["condition"]) if "condition" in d else None

        # Parse branches
        branches: dict[str, list[WorkflowStep]] = {}
        for branch_name, branch_steps in d.get("branches", {}).items():
            branches[branch_name] = [WorkflowStep.from_dict(s) for s in branch_steps]

        # Parse parallel branches
        parallel = [
            [WorkflowStep.from_dict(s) for s in branch]
            for branch in d.get("parallel_branches", [])
        ]

        return cls(
            id=d["id"],
            type=StepType(d.get("type", "action")),
            action=action,
            retry=retry,
            on_failure=FailureStrategy(d.get("on_failure", "fail_fast")),
            condition=condition,
            branches=branches,
            loop_mode=LoopMode(d["loop_mode"]) if "loop_mode" in d else None,
            loop_collection=d.get("loop_collection", ""),
            loop_max=d.get("loop_max", 100),
            parallel_branches=parallel,
            wait_strategy=WaitStrategy(d.get("wait_strategy", "all")),
            sub_workflow_id=d.get("sub_workflow_id", ""),
            wait_for=d.get("wait_for", ""),
            wait_timeout_seconds=d.get("wait_timeout_seconds", 300),
            metadata=d.get("metadata", {}),
        )

    def to_dict(self) -> dict[str, Any]:
        a = self.action
        action_dict: dict[str, Any] = {
            "type": a.type.value,
            "prompt": a.prompt,
            "model": a.model,
            "temperature": a.temperature,
            "message": a.message,
            "assign_to": a.assign_to,
            "assign_value": a.assign_value,
            "url": a.url,
            "method": a.method,
            "script": a.script,
            "level": a.level,
        }
        # Only include non-empty / non-default values to keep JSON compact
        if a.skill_name:
            action_dict["skill_name"] = a.skill_name
            action_dict["skill_params"] = a.skill_params
        if a.contract_name:
            action_dict["contract_name"] = a.contract_name
        if a.headers:
            action_dict["headers"] = a.headers
        if a.body is not None:
            action_dict["body"] = a.body

        d: dict[str, Any] = {
            "id": self.id,
            "type": self.type.value,
            "action": action_dict,
            "on_failure": self.on_failure.value,
        }
        if self.retry:
            d["retry"] = {
                "max_retries": self.retry.max_retries,
                "backoff": self.retry.backoff,
                "base_delay_ms": self.retry.base_delay_ms,
                "max_delay_ms": self.retry.max_delay_ms,
            }
        if self.condition:
            d["condition"] = {
                "op": self.condition.operator.value,
                "left": self.condition.left,
                "right": self.condition.right,
            }
        if self.branches:
            d["branches"] = {
                k: [s.to_dict() for s in v] for k, v in self.branches.items()
            }
        return d


@dataclass
class WorkflowDefinition:
    """A complete workflow definition — a DAG of steps.

    Attributes:
        workflow_id: Unique identifier.
        version: Schema version (default "1.0").
        steps: Ordered list of top-level steps.
        description: Human-readable description.
        metadata: Free-form context (author, tags, etc.).
    """

    workflow_id: str
    version: str = "1.0"
    steps: list[WorkflowStep] = field(default_factory=list)
    description: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> WorkflowDefinition:
        steps = [WorkflowStep.from_dict(s) for s in d.get("steps", [])]
        return cls(
            workflow_id=d["id"],
            version=d.get("version", "1.0"),
            steps=steps,
            description=d.get("description", ""),
            metadata=d.get("metadata", {}),
        )

    @classmethod
    def from_json(cls, raw: str | bytes) -> WorkflowDefinition:
        return cls.from_dict(json.loads(raw))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.workflow_id,
            "version": self.version,
            "description": self.description,
            "steps": [s.to_dict() for s in self.steps],
            "metadata": self.metadata,
        }

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)
