"""Seal — ODD-min field 4.

A Seal is a version-evidence binding: once sealed, an artifact's content
and its evidence record are cryptographically chained together and cannot
be silently altered.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class SealStatus(str, Enum):
    """Lifecycle states of a Seal."""

    SEALED = "sealed"
    UNSEALED = "unsealed"
    NOT_SEALED = "not_sealed"  # explicitly not sealed (rejected, etc.)


@dataclass
class Seal:
    """ODD-min ``seal`` — version-evidence binding for one artifact.

    A Seal binds together:
    * ``artifact_hash`` — hash of the produced artifact.
    * ``evidence_hash`` — hash of the full evidence bundle at seal time.
    * ``seal_hash`` — hash of (artifact_hash || evidence_hash || sealed_at || sealed_by).
      This is the immutable identifier for the sealed record.

    Attributes:
        seal_id: The seal_hash short form (first 16 hex chars).
        artifact_hash: SHA-256 of the artifact content.
        evidence_hash: SHA-256 of the evidence bundle.
        contract_id: Which contract was used to validate.
        validation_status: PASS / FAIL / FREEZE at seal time.
        sealed_at: Unix timestamp of seal operation.
        sealed_by: Who/what triggered the seal (e.g. "system", "human:alice").
        status: SEALED / UNSEALED / NOT_SEALED.
        metadata: Free-form context.
    """

    artifact_hash: str
    evidence_hash: str
    contract_id: str
    validation_status: str
    sealed_at: float = field(default_factory=time.time)
    sealed_by: str = "system"
    status: SealStatus = SealStatus.SEALED
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # seal_hash is computed from the binding components
        binding = json.dumps(
            {
                "artifact_hash": self.artifact_hash,
                "evidence_hash": self.evidence_hash,
                "contract_id": self.contract_id,
                "validation_status": self.validation_status,
                "sealed_at": self.sealed_at,
                "sealed_by": self.sealed_by,
            },
            sort_keys=True,
        )
        self.seal_hash: str = hashlib.sha256(binding.encode()).hexdigest()
        # seal_id is the short public reference
        self.seal_id: str = self.seal_hash[:16]

    @property
    def is_sealed(self) -> bool:
        return self.status is SealStatus.SEALED

    def as_dict(self) -> dict[str, Any]:
        return {
            "seal_id": self.seal_id,
            "seal_hash": self.seal_hash,
            "artifact_hash": self.artifact_hash,
            "evidence_hash": self.evidence_hash,
            "contract_id": self.contract_id,
            "validation_status": self.validation_status,
            "sealed_at": self.sealed_at,
            "sealed_by": self.sealed_by,
            "status": self.status.value,
            "metadata": self.metadata,
        }

    def __repr__(self) -> str:
        return f"Seal(id={self.seal_id!r}, status={self.status.value})"
