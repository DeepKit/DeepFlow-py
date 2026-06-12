"""ValidationResult — ODD-min field 2.

Records the outcome of checking an artifact against a Contract.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ValidationStatus(str, Enum):
    """Possible gate outcomes."""

    PASS = "pass"
    FAIL = "fail"
    FREEZE = "freeze"  # blocked waiting for upstream / human decision


@dataclass
class Violation:
    """One failed constraint check."""

    field: str
    constraint: str
    expected: Any
    actual: Any
    message: str = ""


@dataclass
class ValidationResult:
    """ODD-min ``validation`` — the pass/fail record for one contract check.

    Attributes:
        contract_name: Which contract was checked.
        status: PASS / FAIL / FREEZE.
        violations: List of individual failures (empty on pass).
        checked_at: Unix timestamp of when the check ran.
        checker: Name of the component that performed the check.
        metadata: Free-form context (e.g. which step produced the artifact).
    """

    contract_name: str
    status: ValidationStatus = ValidationStatus.PASS
    violations: list[Violation] = field(default_factory=list)
    checked_at: float = field(default_factory=time.time)
    checker: str = "guard"
    metadata: dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------
    # Convenience constructors
    # ------------------------------------------------------------------

    @classmethod
    def pass_(cls, contract_name: str, **meta: Any) -> ValidationResult:
        return cls(contract_name=contract_name, status=ValidationStatus.PASS, metadata=meta)

    @classmethod
    def fail(
        cls,
        contract_name: str,
        *,
        violations: list[Violation] | None = None,
        checker: str = "guard",
        **meta: Any,
    ) -> ValidationResult:
        return cls(
            contract_name=contract_name,
            status=ValidationStatus.FAIL,
            violations=violations or [],
            checker=checker,
            metadata=meta,
        )

    @classmethod
    def freeze(
        cls,
        contract_name: str,
        reason: str = "",
        **meta: Any,
    ) -> ValidationResult:
        return cls(
            contract_name=contract_name,
            status=ValidationStatus.FREEZE,
            metadata={"freeze_reason": reason, **meta},
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @property
    def passed(self) -> bool:
        return self.status is ValidationStatus.PASS

    def add_violation(
        self,
        field: str,
        constraint: str,
        expected: Any,
        actual: Any,
        message: str = "",
    ) -> None:
        self.violations.append(
            Violation(field=field, constraint=constraint, expected=expected, actual=actual, message=message)
        )
        if self.status is ValidationStatus.PASS:
            self.status = ValidationStatus.FAIL

    def as_dict(self) -> dict[str, Any]:
        return {
            "contract_name": self.contract_name,
            "status": self.status.value,
            "violations": [
                {
                    "field": v.field,
                    "constraint": v.constraint,
                    "expected": v.expected,
                    "actual": v.actual,
                    "message": v.message,
                }
                for v in self.violations
            ],
            "checked_at": self.checked_at,
            "checker": self.checker,
            "metadata": self.metadata,
        }

    def __repr__(self) -> str:
        return (
            f"ValidationResult(contract={self.contract_name!r}, "
            f"status={self.status.value}, "
            f"violations={len(self.violations)})"
        )
