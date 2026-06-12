"""GuardEngine — contract enforcement.

Maps Delphi's Guard concept + DeepFlow.Security.Sanitizer.

Guard's job is simple: given a Contract and an artifact, say PASS or FAIL
with specific violations. It does NOT modify the artifact.
"""

from __future__ import annotations

from typing import Any

from deepflow.types.contract import Contract, MustNotChange
from deepflow.types.validation import ValidationResult, ValidationStatus, Violation
from deepflow.workflow.errors import ContractError


class GuardEngine:
    """Enforces Contract checks against artifacts.

    Usage::

        guard = GuardEngine(contract_registry=...)
        result = guard.validate("summary", artifact_dict)
        if not result.passed:
            raise ContractError(...)
    """

    def __init__(self) -> None:
        self._contracts: dict[str, Contract] = {}

    # ------------------------------------------------------------------
    # Contract registry
    # ------------------------------------------------------------------

    def register(self, contract: Contract) -> None:
        """Add a contract to the engine's registry."""
        self._contracts[contract.name] = contract

    def get(self, name: str) -> Contract:
        if name not in self._contracts:
            raise ContractError(f"Contract {name!r} not registered")
        return self._contracts[name]

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def validate(
        self,
        contract_name: str,
        artifact: dict[str, Any],
        *,
        input_snapshot: dict[str, Any] | None = None,
        checker: str = "guard",
    ) -> ValidationResult:
        """Check *artifact* against the named Contract.

        Parameters:
            contract_name: Which contract to check against.
            artifact: The AI-produced output to validate.
            input_snapshot: Original input (needed for must_not_change checks).
            checker: Identifier for the component that triggered this check.

        Returns:
            ValidationResult with PASS or FAIL status and violation list.
        """
        contract = self.get(contract_name)
        result = ValidationResult.pass_(contract_name, checker=checker)

        # 1. Schema / required-field checks
        self._check_schema(contract, artifact, result)

        # 2. must_not_change checks (requires input snapshot)
        if input_snapshot is not None:
            self._check_immutability(contract, artifact, input_snapshot, result)

        return result

    # ------------------------------------------------------------------
    # Private validators
    # ------------------------------------------------------------------

    def _check_schema(
        self,
        contract: Contract,
        artifact: dict[str, Any],
        result: ValidationResult,
    ) -> None:
        """Validate artifact fields against the contract schema.

        Accepts two schema formats:
          - Simple:  ``{"name": "str"}``  — type-only, all required
          - Detailed: ``{"name": {"type": "str", "required": true, "min": 0}}``
        """
        schema = contract.as_schema()
        for field_name, spec in schema.items():
            # Unwrap: spec may be a bare type-string ("str") or a detail dict
            if isinstance(spec, str):
                field_type = spec
                required = True
                constraints: dict[str, Any] = {}
            elif isinstance(spec, dict):
                field_type = spec.get("type", "any")
                required = spec.get("required", True)
                constraints = {k: v for k, v in spec.items() if k not in ("type", "required")}
            else:
                continue  # unknown schema format — skip

            if required and field_name not in artifact:
                result.add_violation(
                    field=field_name,
                    constraint="required",
                    expected="present",
                    actual="missing",
                    message=f"Required field {field_name!r} is missing",
                )
                continue

            if field_name not in artifact:
                continue

            value = artifact[field_name]

            # Type check
            type_map: dict[str, type | tuple[type, ...]] = {
                "str": str,
                "int": int,
                "float": (int, float),
                "bool": bool,
                "list": list,
                "dict": dict,
                "any": object,
            }
            expected_py = type_map.get(field_type)
            if expected_py and field_type != "any" and not isinstance(value, expected_py):
                result.add_violation(
                    field=field_name,
                    constraint="type",
                    expected=field_type,
                    actual=type(value).__name__,
                    message=f"Field {field_name!r}: expected {field_type}, got {type(value).__name__}",
                )

            # Numeric constraints
            if isinstance(value, (int, float)):
                if "min" in constraints and value < constraints["min"]:
                    result.add_violation(
                        field=field_name,
                        constraint="min",
                        expected=f">= {constraints['min']}",
                        actual=value,
                    )
                if "max" in constraints and value > constraints["max"]:
                    result.add_violation(
                        field=field_name,
                        constraint="max",
                        expected=f"<= {constraints['max']}",
                        actual=value,
                    )

            # Enum constraint
            if "enum" in constraints and value not in constraints["enum"]:
                result.add_violation(
                    field=field_name,
                    constraint="enum",
                    expected=constraints["enum"],
                    actual=value,
                )

    def _check_immutability(
        self,
        contract: Contract,
        artifact: dict[str, Any],
        input_snapshot: dict[str, Any],
        result: ValidationResult,
    ) -> None:
        """Verify that must_not_change fields are identical to input."""
        for path in contract.must_not_change:
            input_val = self._get_path(input_snapshot, path)
            output_val = self._get_path(artifact, path)
            if input_val != output_val:
                result.add_violation(
                    field=path,
                    constraint="immutable",
                    expected=input_val,
                    actual=output_val,
                    message=f"Field {path!r} was modified (must_not_change violated)",
                )

    @staticmethod
    def _get_path(d: dict[str, Any], path: str) -> Any:
        """Get a value by dot-path from a dict."""
        parts = path.split(".")
        cur: Any = d
        for p in parts:
            if isinstance(cur, dict):
                cur = cur.get(p)
            else:
                return None
            if cur is None:
                return None
        return cur

    # ------------------------------------------------------------------
    # Dunder
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        return f"GuardEngine(contracts={list(self._contracts.keys())})"
