"""EvidenceRecord / EvidenceBundle — ODD-min field 3.

Records the full audit trail for one artifact production event:
what was asked, what was produced, what decision was made, and when.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EvidenceSource(str, Enum):
    """Where this evidence came from."""

    LLM = "llm"
    SKILL = "skill"
    HUMAN = "human"
    SYSTEM = "system"
    GUARD = "guard"


@dataclass
class EvidenceRecord:
    """One atom of audit evidence.

    Attributes:
        source: Who/what produced this record.
        artifact: The input, output, or intermediate value being recorded.
        artifact_hash: SHA-256 of the artifact for tamper detection.
        timestamp: Unix timestamp.
        workflow_id: The workflow instance this belongs to.
        step_id: The step that produced this artifact.
        metadata: Free-form context.
    """

    source: EvidenceSource
    artifact: Any
    workflow_id: str
    step_id: str
    artifact_hash: str = ""
    timestamp: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.artifact_hash:
            blob = json.dumps(self.artifact, sort_keys=True, default=str)
            self.artifact_hash = hashlib.sha256(blob.encode()).hexdigest()

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": self.source.value,
            "artifact": self.artifact,
            "artifact_hash": self.artifact_hash,
            "timestamp": self.timestamp,
            "workflow_id": self.workflow_id,
            "step_id": self.step_id,
            "metadata": self.metadata,
        }


class EvidenceBundle:
    """Collects all EvidenceRecords for one workflow run.

    This is the ODD-min ``evidence`` field: the full, ordered, tamper-evident
    audit trail from input request to sealed output.
    """

    def __init__(self, workflow_id: str) -> None:
        self.workflow_id = workflow_id
        self._records: list[EvidenceRecord] = []

    def add(
        self,
        source: EvidenceSource,
        artifact: Any,
        step_id: str,
        **meta: Any,
    ) -> EvidenceRecord:
        rec = EvidenceRecord(
            source=source,
            artifact=artifact,
            workflow_id=self.workflow_id,
            step_id=step_id,
            metadata=meta,
        )
        self._records.append(rec)
        return rec

    def all(self) -> list[EvidenceRecord]:
        return list(self._records)

    def __len__(self) -> int:
        return len(self._records)

    def as_dict(self) -> dict[str, Any]:
        return {
            "workflow_id": self.workflow_id,
            "record_count": len(self._records),
            "records": [r.as_dict() for r in self._records],
        }
