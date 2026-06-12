# DeepFlow Python — Phase 1 Architecture Design

> Status: Draft v0.1 | 2026-06-12
> Basis: Delphi Source/ (71 files, ~77K LOC) + ODD-min 5-field ABI

---

## 1. Design Constraints

| Constraint | Decision |
|-----------|---------|
| Language | Python 3.11+ (dataclass, typing, asyncio) |
| Dependencies | stdlib + pydantic + httpx + aiosqlite. No Celery/Redis in Phase 1. |
| Package name | `deepflow` (PyPI) |
| License | MIT (code), CC-BY-4.0 (docs/papers) |
| Delphi parity | API-compatible JSON workflow schema; ODD-min ABI identical |

---

## 2. Module Map

```
deepflow/
├── __init__.py              # version, public API re-exports
├── py.typed                 # PEP 561 marker
│
├── types/                   # ODD-min 5-field ABI + shared types
│   ├── __init__.py
│   ├── contract.py          # Contract, ContractField, Constraint
│   ├── validation.py        # ValidationResult, Validator
│   ├── evidence.py          # EvidenceRecord, EvidenceBundle
│   ├── seal.py              # Seal, SealStatus
│   └── rollback.py          # RollbackSpec, RecallRecord
│
├── workflow/
│   ├── __init__.py
│   ├── definition.py        # WorkflowDefinition, Step, Action, Condition
│   ├── context.py           # WorkflowContext, ScopeFrame, VariableValue
│   ├── executor.py          # WorkflowExecutor, StepResult, ExecutionCursor
│   ├── state.py             # WorkflowInstance, WorkflowSnapshot, StateStore
│   └── errors.py            # DeepFlowError, WorkflowError, StepError
│
├── llm/
│   ├── __init__.py
│   ├── adapter.py           # LLMAdapter, LLMResponse, LLMUsage
│   ├── openai_client.py     # OpenAI backend
│   └── claude_client.py     # Claude backend
│
├── guard/
│   ├── __init__.py
│   ├── engine.py            # GuardEngine, GuardRule, GuardResult
│   └── sanitizer.py         # ExpressionSanitizer (prompt injection defense)
│
├── skill/
│   ├── __init__.py
│   ├── types.py             # SkillInfo, SkillRequest, SkillResponse
│   ├── executor.py          # SkillExecutor, SkillClient
│   └── http_client.py       # HTTP-based skill invocation
│
├── storage/
│   ├── __init__.py
│   ├── sqlite.py            # SQLiteStateStore (Phase 1 default)
│   └── postgres.py          # PostgreSQLStateStore (Phase 2)
│
├── events/
│   ├── __init__.py
│   ├── store.py             # EventStore (append-only)
│   └── replay.py            # EventReplay
│
└── security/
    ├── __init__.py
    ├── rate_limit.py        # RateLimiter
    └── audit.py             # AuditLogger
```

---

## 3. ODD-min 5-field ABI — Python Mapping

| ODD field | Python type | Notes |
|-----------|------------|-------|
| `contract` | `Contract` | JSON Schema + constraints |
| `validation` | `ValidationResult` | pass/fail/evidence |
| `evidence` | `EvidenceRecord` | input/output/decision/artifact |
| `seal` | `Seal` | version-evidence binding |
| `rollback-recall` | `RollbackSpec` | trigger condition + rollback path |

---

## 4. Public API Surface (Phase 1)

```python
# Three entry points that cover 80% of use cases:

from deepflow import Workflow, Contract, LLMAdapter

# 1. Define a contract (ODD-min: contract field)
contract = Contract(
    name="summary",
    schema={"text": str, "confidence": float},
    must_not_change=["system_prompt"],
)

# 2. Define a workflow with contract enforcement
wf = Workflow("summarize")
wf.add_step("call_llm", action="llm", prompt="Summarize: {{input.text}}")
wf.add_step("validate", guard=contract)           # ODD-min: validation field
wf.add_step("seal", seal=True)                    # ODD-min: seal field

# 3. Run with LLM backend
result = wf.run({"text": "..."}, llm=LLMAdapter.openai(api_key="..."))
# result carries: output, validation_result, evidence, seal_id
```

---

## 5. Implementation Order

| Order | Module | Size (est.) | Dependency |
|-------|--------|------------|-----------|
| 1 | `types/` | ~300 LOC | none |
| 2 | `workflow/definition.py` | ~400 LOC | types |
| 3 | `workflow/context.py` | ~200 LOC | definition |
| 4 | `workflow/errors.py` | ~50 LOC | none |
| 5 | `workflow/executor.py` | ~500 LOC | definition, context, errors |
| 6 | `workflow/state.py` | ~200 LOC | definition |
| 7 | `llm/adapter.py` + backends | ~300 LOC | httpx |
| 8 | `guard/engine.py` | ~200 LOC | types, llm |
| 9 | `skill/types.py` + `http_client.py` | ~200 LOC | httpx |
| 10 | `storage/sqlite.py` | ~250 LOC | aiosqlite |
| 11 | `events/store.py` | ~200 LOC | storage |
| 12 | `security/audit.py` | ~150 LOC | events |
| **Total** | | **~2,750 LOC** | |

---

## 6. Phase 2+ Roadmap (not in this PR)

| Module | When |
|--------|------|
| `storage/postgres.py` | Phase 2 |
| Multi-tenant (`tenant/`) | Phase 2 |
| Plugin system (`plugin/`) | Phase 2 |
| MCP support (`mcp/`) | Phase 3 |
| WebSocket realtime (`realtime/`) | Phase 3 |
| Kafka/RabbitMQ queue | Phase 3+ |
| Web Editor (HTMX) | Phase 3 |

---

## 7. Testing Strategy

```
tests/
├── unit/
│   ├── test_contract.py
│   ├── test_context.py
│   ├── test_executor.py
│   └── test_llm_adapter.py
├── integration/
│   └── test_e2e_workflow.py
└── conftest.py              # shared fixtures
```

Phase 1 target: all unit tests green, 1 E2E workflow passing.
