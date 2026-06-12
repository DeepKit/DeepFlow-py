"""WorkflowExecutor — step execution engine.

Maps Delphi's TWorkflowExecutor, TStepResult, TExecutionCursor.

Phase 1 scope:
  - Linear step execution
  - Conditional branching (then/else)
  - Loops (for_each / while / repeat)
  - Action types: llm / guard / seal / assign / log
  - Failure strategies: fail_fast / continue

Not in Phase 1 (will be added later):
  - Parallel execution (requires asyncio restructuring)
  - Sub-workflow invocation
  - Wait / human-in-the-loop
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from deepflow.workflow.definition import (
    ActionDefinition,
    ActionType,
    ConditionExpression,
    FailureStrategy,
    RetryPolicy,
    StepType,
    WaitStrategy,
    WorkflowStep,
    WorkflowDefinition,
)
from deepflow.workflow.context import WorkflowContext
from deepflow.workflow.errors import StepError, WorkflowError
from deepflow.workflow.state import WorkflowInstance, InstanceStatus


@dataclass
class StepResult:
    """Result of executing one workflow step."""

    success: bool
    output: Any = None
    error_code: str = ""
    error_message: str = ""
    next_step_id: str = ""  # explicit jump target (empty = proceed sequentially)
    needs_wait: bool = False
    wait_data: dict[str, Any] = field(default_factory=dict)
    executed_at: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def ok(cls, output: Any = None, *, next_step: str = "") -> StepResult:
        return cls(success=True, output=output, next_step_id=next_step)

    @classmethod
    def fail(
        cls,
        code: str = "",
        message: str = "",
        *,
        retryable: bool = False,
    ) -> StepResult:
        return cls(
            success=False,
            error_code=code,
            error_message=message,
            metadata={"retryable": retryable},
        )

    @classmethod
    def wait(cls, wait_data: dict[str, Any]) -> StepResult:
        return cls(success=False, needs_wait=True, wait_data=wait_data)


class WorkflowExecutor:
    """Executes a WorkflowDefinition against a WorkflowContext.

    Usage::

        executor = WorkflowExecutor(definition)
        result = executor.run(initial_input={"text": "hello"})
    """

    def __init__(
        self,
        definition: WorkflowDefinition,
        *,
        llm_adapter: Any | None = None,
        guard_engine: Any | None = None,
        seal_store: Any | None = None,
        max_retries: int = 3,
    ) -> None:
        self.definition = definition
        self.llm = llm_adapter
        self.guard = guard_engine
        self.seal_store = seal_store
        self.max_retries = max_retries

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(
        self,
        initial_input: dict[str, Any],
        *,
        workflow_id: str | None = None,
        user_id: str = "",
        correlation_id: str = "",
    ) -> "WorkflowResult":
        """Run the workflow synchronously and return the final result."""
        wf_id = workflow_id or self.definition.workflow_id
        ctx = WorkflowContext(wf_id)
        ctx.input.data = dict(initial_input)

        instance = WorkflowInstance(
            instance_id=wf_id,
            workflow_id=wf_id,
            user_id=user_id,
            correlation_id=correlation_id,
        )

        try:
            instance.status = InstanceStatus.RUNNING
            self._execute_steps(self.definition.steps, ctx, instance)
            instance.status = InstanceStatus.COMPLETED
            instance.completed_at = time.time()
        except StepError as exc:
            instance.status = InstanceStatus.FAILED
            instance.error_code = exc.error_code
            instance.error_message = str(exc)
            instance.completed_at = time.time()

        return WorkflowResult(
            instance=instance,
            context=ctx,
            output=dict(ctx.output.data),
        )

    # ------------------------------------------------------------------
    # Internal execution
    # ------------------------------------------------------------------

    def _execute_steps(
        self,
        steps: list[WorkflowStep],
        ctx: WorkflowContext,
        instance: WorkflowInstance,
    ) -> None:
        """Execute a list of steps in order."""
        i = 0
        while i < len(steps):
            step = steps[i]
            instance.current_step_id = step.id
            instance.current_step_index = i

            result = self._execute_step(step, ctx, instance)

            if not result.success:
                self._handle_failure(step, result, ctx, instance)
                # After failure handling, decide whether to continue
                if step.on_failure == FailureStrategy.FAIL_FAST:
                    raise StepError(
                        step.id,
                        result.error_message or f"Step {step.id} failed",
                        error_code=result.error_code,
                    )
                if step.on_failure == FailureStrategy.ROLLBACK:
                    # TODO: invoke rollback logic in Phase 2
                    raise StepError(step.id, "rollback not yet implemented")
                # CONTINUE: skip to next step

            # Branch on explicit next_step_id
            if result.next_step_id:
                i = self._find_step_index(steps, result.next_step_id)
                if i < 0:
                    raise WorkflowError(
                        f"Step {step.id} returned next_step_id={result.next_step_id!r} "
                        "but no such step exists"
                    )
                i += 1
                continue

            # Branch on conditions
            if step.type == StepType.CONDITION:
                branch = result.output or "else"
                branch_steps = step.branches.get(branch, step.branches.get("else", []))
                self._execute_steps(branch_steps, ctx, instance)
                i += 1
                continue

            # Loop execution
            if step.type == StepType.LOOP:
                i = self._execute_loop(step, ctx, instance, i)
                continue

            # End step
            if step.type == StepType.END:
                break

            # Sub-workflow (not implemented in Phase 1)
            if step.type == StepType.SUB_WORKFLOW:
                raise NotImplementedError("sub_workflow: Phase 2+")

            # Parallel (not implemented in Phase 1)
            if step.type == StepType.PARALLEL:
                raise NotImplementedError("parallel: Phase 2+")

            # Wait (not implemented in Phase 1)
            if step.type == StepType.WAIT:
                raise NotImplementedError("wait: Phase 2+")

            i += 1

    def _execute_step(
        self,
        step: WorkflowStep,
        ctx: WorkflowContext,
        instance: WorkflowInstance,
    ) -> StepResult:
        """Execute a single step with retry."""
        last_error: StepError | None = None
        retries = step.retry.max_retries if step.retry else self.max_retries

        for attempt in range(retries + 1):
            try:
                return self._do_execute(step, ctx, instance)
            except StepError as exc:
                last_error = exc
                if attempt < retries and exc.retryable:
                    delay = self._backoff(attempt, step.retry)
                    time.sleep(delay)
                    continue
                return StepResult.fail(exc.error_code, str(exc))

        return StepResult.fail(
            last_error.error_code if last_error else "UNKNOWN",
            last_error.error_message if last_error else "max retries exceeded",
        )

    def _do_execute(
        self,
        step: WorkflowStep,
        ctx: WorkflowContext,
        instance: WorkflowInstance,
    ) -> StepResult:
        """Actual step execution (no retry)."""
        action = step.action
        resolved_prompt = ctx.resolve(action.prompt)

        action_type = action.type
        match action_type:
            case ActionType.LLM:
                return self._exec_llm(action, resolved_prompt, ctx, step)
            case ActionType.GUARD:
                return self._exec_guard(action, ctx, step)
            case ActionType.SEAL:
                return self._exec_seal(ctx, step)
            case ActionType.ASSIGN:
                return self._exec_assign(action, ctx)
            case ActionType.LOG:
                return self._exec_log(action, ctx, step)
            case ActionType.SKILL:
                raise NotImplementedError("skill action: Phase 2+")
            case ActionType.HTTP:
                raise NotImplementedError("http action: Phase 2+")
            case ActionType.SCRIPT:
                raise NotImplementedError("script action: Phase 2+")
            case _:
                raise StepError(step.id, f"Unknown action type: {action_type}")

    # ------------------------------------------------------------------
    # Action executors
    # ------------------------------------------------------------------

    def _exec_llm(
        self,
        action: ActionDefinition,
        resolved_prompt: str,
        ctx: WorkflowContext,
        step: WorkflowStep,
    ) -> StepResult:
        if self.llm is None:
            return StepResult.fail(
                "NO_LLM_ADAPTER",
                "No LLM adapter configured for workflow",
            )
        response = self.llm.complete(
            prompt=resolved_prompt,
            model=action.model or None,
            temperature=action.temperature,
        )
        raw = response.text
        # Store raw text in step scope (for per-step inspection / debugging)
        ctx.step.set("output_raw", raw)
        # Try to parse as JSON — if it parses, promote structured fields
        # to ctx.output so GuardEngine can validate them against the contract.
        # If it doesn't parse, store under "text" key as fallback.
        parsed = self._try_parse_json(raw)
        if parsed is not None:
            ctx.output.data.update(parsed)
        else:
            ctx.output.data["text"] = raw
        return StepResult.ok(raw)

    @staticmethod
    def _try_parse_json(text: str) -> dict[str, Any] | None:
        """Attempt to parse text as JSON. Returns dict or None."""
        import json

        stripped = text.strip()
        # Unwrap markdown code fences if present
        if stripped.startswith("```"):
            lines = stripped.splitlines()
            # drop first (```) and last (```) lines
            stripped = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:]).strip()
        try:
            result = json.loads(stripped)
            if isinstance(result, dict):
                return result
        except (json.JSONDecodeError, TypeError):
            pass
        # Try to extract JSON object from mixed text (e.g. "Here is: { ... }")
        import re
        match = re.search(r"\{.*\}", stripped, re.DOTALL)
        if match:
            try:
                result = json.loads(match.group())
                if isinstance(result, dict):
                    return result
            except (json.JSONDecodeError, TypeError):
                pass
        return None

    def _exec_guard(
        self,
        action: ActionDefinition,
        ctx: WorkflowContext,
        step: WorkflowStep,
    ) -> StepResult:
        from deepflow.workflow.errors import ContractError

        if self.guard is None:
            return StepResult.fail("NO_GUARD", "No guard engine configured")
        # The artifact to validate is the accumulated workflow output
        # (LLM outputs are promoted to ctx.output by _exec_llm).
        artifact = dict(ctx.output.data)
        if not artifact:
            # Fallback: use step scope if nothing in output yet
            artifact = dict(ctx.step.data)
        try:
            result = self.guard.validate(action.contract_name, artifact)
        except ContractError as exc:
            return StepResult.fail("CONTRACT_NOT_FOUND", str(exc), retryable=False)
        if result.passed:
            # Record validation in output for downstream steps
            ctx.output.set("_validation_result", result.as_dict())
            return StepResult.ok({"validation": result.as_dict()})
        return StepResult.fail(
            "CONTRACT_VIOLATION",
            f"Contract {action.contract_name} failed: "
            + "; ".join(v.message or f"{v.field}: {v.constraint}" for v in result.violations),
        )

    def _exec_seal(self, ctx: WorkflowContext, step: WorkflowStep) -> StepResult:
        if self.seal_store is None:
            return StepResult.fail("NO_SEAL_STORE", "No seal store configured")
        # Seal the full workflow output (aggregated LLM results)
        artifact = dict(ctx.output.data)
        # Derive contract_id from guard step's contract
        contract_id = ""
        for s in self.definition.steps:
            if s.action.contract_name:
                contract_id = s.action.contract_name
                break
        validation_status = "pass"
        val_result = ctx.output.get("_validation_result")
        if val_result and val_result.get("status") == "fail":
            validation_status = "fail"
        seal = self.seal_store.seal(
            artifact, ctx=ctx, step_id=step.id,
            contract_id=contract_id,
            validation_status=validation_status,
        )
        # Promote seal info into output so it appears in WorkflowResult
        seal_info = {"seal_id": seal.seal_id, "seal_hash": seal.seal_hash}
        ctx.output.data.update(seal_info)
        return StepResult.ok(seal_info)

    def _exec_assign(self, action: ActionDefinition, ctx: WorkflowContext) -> StepResult:
        target = action.assign_to
        value = ctx.resolve(action.assign_value) if isinstance(action.assign_value, str) else action.assign_value
        if "." in target:
            scope, _, key = target.rpartition(".")
            ctx.set(key, value, scope=scope)
        else:
            ctx.set(target, value)
        return StepResult.ok({"assigned": target, "value": value})

    def _exec_log(self, action: ActionDefinition, ctx: WorkflowContext, step: WorkflowStep) -> StepResult:
        # In Phase 1, log to stdout; Phase 2 will pipe to AuditLogger
        resolved = ctx.resolve(action.message) if action.message else f"[{step.id}]"
        print(f"[{action.level.upper()}] {resolved}")
        return StepResult.ok()

    # ------------------------------------------------------------------
    # Loop handling
    # ------------------------------------------------------------------

    def _execute_loop(
        self,
        step: WorkflowStep,
        ctx: WorkflowContext,
        instance: WorkflowInstance,
        step_index: int,
    ) -> int:
        """Execute a loop step. Returns the next step index."""
        if step.loop_mode is None:
            raise StepError(step.id, "Loop step has no loop_mode")

        match step.loop_mode:
            case LoopMode.FOR_EACH:
                items = self._resolve_collection(step.loop_collection, ctx)
                for item in items[: step.loop_max]:
                    ctx.step.set("_loop_item", item)
                    ctx.step.set("_loop_index", items.index(item))
                    self._execute_steps(step.branches.get("body", []), ctx, instance)
            case LoopMode.REPEAT:
                for i in range(step.loop_max):
                    ctx.step.set("_loop_index", i)
                    self._execute_steps(step.branches.get("body", []), ctx, instance)
            case LoopMode.WHILE:
                idx = 0
                while idx < step.loop_max:
                    if not step.condition or not step.condition.evaluate(ctx.snapshot()):
                        break
                    ctx.step.set("_loop_index", idx)
                    self._execute_steps(step.branches.get("body", []), ctx, instance)
                    idx += 1
            case _:
                raise NotImplementedError(
                    f"Loop mode {step.loop_mode.value} not implemented"
                )

        return step_index + 1

    # ------------------------------------------------------------------
    # Failure handling
    # ------------------------------------------------------------------

    def _handle_failure(
        self,
        step: WorkflowStep,
        result: StepResult,
        ctx: WorkflowContext,
        instance: WorkflowInstance,
    ) -> None:
        """Log failure; Phase 2 will emit audit events here."""
        ctx.workflow.set(
            f"_last_failure_{step.id}",
            {
                "step_id": step.id,
                "error_code": result.error_code,
                "error_message": result.error_message,
                "timestamp": time.time(),
            },
        )

    # ------------------------------------------------------------------
    # Retry backoff
    # ------------------------------------------------------------------

    @staticmethod
    def _backoff(attempt: int, policy: RetryPolicy | None) -> float:
        if policy is None:
            return min(0.1 * (2**attempt), 30.0)
        base = policy.base_delay_ms / 1000.0
        match policy.backoff:
            case "fixed":
                return base
            case "linear":
                return min(base * (attempt + 1), policy.max_delay_ms / 1000.0)
            case "exponential":
                return min(base * (2**attempt), policy.max_delay_ms / 1000.0)
            case _:
                return base

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _find_step_index(steps: list[WorkflowStep], step_id: str) -> int:
        for i, s in enumerate(steps):
            if s.id == step_id:
                return i
        return -1

    @staticmethod
    def _resolve_collection(path: str, ctx: WorkflowContext) -> list[Any]:
        val = ctx._resolve_path(path)
        if val is None:
            return []
        if isinstance(val, list):
            return val
        return [val]


class WorkflowResult:
    """Final result of a workflow execution."""

    def __init__(
        self,
        instance: WorkflowInstance,
        context: WorkflowContext,
        output: dict[str, Any],
    ) -> None:
        self.instance = instance
        self.context = context
        self.output = output

    @property
    def success(self) -> bool:
        return self.instance.status is InstanceStatus.COMPLETED

    @property
    def seal_id(self) -> str | None:
        # populated by seal action if it ran
        return self.output.get("seal_id")

    def __repr__(self) -> str:
        status = self.instance.status.value
        return f"WorkflowResult(status={status}, output_keys={list(self.output.keys())})"
