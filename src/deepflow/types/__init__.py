"""ODD-min 5-field ABI types.

contract     — what a valid artifact looks like
validation   — pass/fail/evidence for a contract check
evidence     — audit trail record (input, output, decision, artifact)
seal         — version-evidence binding
rollback     — rollback spec and recall record
"""

from deepflow.types.contract import (
    Contract,
    ContractField,
    MustNotChange,
)
from deepflow.types.validation import (
    ValidationResult,
    ValidationStatus,
)
from deepflow.types.evidence import (
    EvidenceRecord,
    EvidenceBundle,
    EvidenceSource,
)
from deepflow.types.seal import (
    Seal,
    SealStatus,
)
from deepflow.types.rollback import (
    RollbackSpec,
    RecallRecord,
    RollbackStatus,
)

__all__ = [
    # contract
    "Contract",
    "ContractField",
    "Constraint",
    "ConstraintType",
    "MustNotChange",
    # validation
    "ValidationResult",
    "ValidationStatus",
    # evidence
    "EvidenceRecord",
    "EvidenceBundle",
    "EvidenceSource",
    # seal
    "Seal",
    "SealStatus",
    # rollback
    "RollbackSpec",
    "RecallRecord",
    "RollbackStatus",
]
