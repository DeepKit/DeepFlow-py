"""Contract — ODD-min field 1.

A Contract defines what a valid AI-produced artifact looks like.
It is the precondition for any seal or release gate.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class ConstraintType(str, Enum):
    """Kinds of constraints a ContractField can carry."""

    REQUIRED = "required"
    MIN = "min"
    MAX = "max"
    ENUM = "enum"
    PATTERN = "pattern"
    MUST_NOT_CHANGE = "must_not_change"


class MustNotChange:
    """Declares that specific fields must remain identical to their input values.

    This is the enforcement surface for "the AI must not alter the system prompt"
    and similar invariants.  Implemented as a frozen list of field-path strings.
    """

    __slots__ = ("fields",)

    def __init__(self, *fields: str) -> None:
        self.fields: tuple[str, ...] = tuple(fields)

    def __repr__(self) -> str:
        return f"MustNotChange({', '.join(self.fields)})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, MustNotChange):
            return NotImplemented
        return self.fields == other.fields

    def __hash__(self) -> int:
        return hash(self.fields)


@dataclass(frozen=True)
class ContractField:
    """One field inside a Contract's schema."""

    name: str
    type_hint: str  # 'str' | 'int' | 'float' | 'bool' | 'list' | 'dict'
    required: bool = True
    constraints: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"type": self.type_hint, "required": self.required}
        if self.constraints:
            d["constraints"] = self.constraints
        return d


class Contract(BaseModel):
    """ODD-min ``contract`` — the definition of a valid artifact.

    A Contract is composed of:

    * ``name`` — unique identifier for this contract.
    * ``schema`` — a JSON-Schema-compatible dict (or a list of ``ContractField``).
    * ``must_not_change`` — field paths that must be byte-identical to the input.
    * ``metadata`` — free-form provenance (who wrote it, when, why).
    """

    name: str = Field(..., description="Unique contract name")
    schema: dict[str, Any] | list[ContractField] = Field(
        default_factory=dict, description="JSON-Schema-compatible artifact shape"
    )
    must_not_change: list[str] = Field(
        default_factory=list,
        description="Field paths (dot notation) that must not change between input and output",
    )
    metadata: dict[str, Any] = Field(default_factory=dict)

    model_config = {"populate_by_name": True}

    @field_validator("schema", mode="before")
    @classmethod
    def _coerce_fields(cls, v: Any) -> Any:
        if isinstance(v, list):
            return {f.name: f.as_dict() for f in v}
        # Normalize Python type objects to string names for JSON compatibility
        if isinstance(v, dict):
            result: dict[str, Any] = {}
            for k, val in v.items():
                if isinstance(val, type):
                    result[k] = val.__name__
                elif isinstance(val, dict):
                    inner: dict[str, Any] = {}
                    for ik, iv in val.items():
                        if isinstance(iv, type):
                            inner[ik] = iv.__name__
                        else:
                            inner[ik] = iv
                    result[k] = inner
                else:
                    result[k] = val
            return result
        return v

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @property
    def contract_id(self) -> str:
        """Stable hash of this contract's content."""
        blob = json.dumps(self.model_dump(), sort_keys=True, default=str)
        return hashlib.sha256(blob.encode()).hexdigest()[:16]

    def as_schema(self) -> dict[str, Any]:
        """Return a plain JSON-Schema-compatible dict (no pydantic wrapper)."""
        if isinstance(self.schema, list):
            return {f.name: f.as_dict() for f in self.schema}
        return dict(self.schema)

    def __repr__(self) -> str:
        return f"Contract(name={self.name!r}, id={self.contract_id})"
