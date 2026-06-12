"""DeepFlow error hierarchy.

All DeepFlow exceptions inherit from DeepFlowError so callers can catch
the whole family with one except clause.
"""

from __future__ import annotations


class DeepFlowError(Exception):
    """Base exception for all DeepFlow errors."""


class WorkflowError(DeepFlowError):
    """Base exception for workflow-level errors."""


class StepError(DeepFlowError):
    """Raised when a single workflow step fails."""

    def __init__(
        self,
        step_id: str,
        message: str,
        *,
        error_code: str = "",
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.step_id = step_id
        self.error_code = error_code
        self.retryable = retryable


class ContractError(DeepFlowError):
    """Raised when contract validation fails."""


class LLMError(DeepFlowError):
    """Raised when an LLM call fails."""


class SkillError(DeepFlowError):
    """Raised when a Skill call fails."""


class StorageError(DeepFlowError):
    """Raised when the persistence layer fails."""


class EventError(DeepFlowError):
    """Raised when the event store fails."""
