"""Workflow module — core execution engine.

Public surface:
    WorkflowDefinition, WorkflowStep, ActionDefinition
    WorkflowContext, WorkflowExecutor, WorkflowResult
    StepResult, StepType, ActionType, InstanceStatus
"""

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
from deepflow.workflow.state import InstanceStatus, WorkflowInstance, WorkflowSnapshot
from deepflow.workflow.errors import (
    DeepFlowError,
    StepError,
    WorkflowError,
)

__all__ = [
    "WorkflowDefinition",
    "WorkflowStep",
    "ActionDefinition",
    "WorkflowContext",
    "WorkflowExecutor",
    "WorkflowResult",
    "StepResult",
    "WorkflowInstance",
    "WorkflowSnapshot",
    "StepType",
    "ActionType",
    "InstanceStatus",
    "ConditionOperator",
    "FailureStrategy",
    "LoopMode",
    "WaitStrategy",
    "RetryPolicy",
    "DeepFlowError",
    "StepError",
    "WorkflowError",
]
