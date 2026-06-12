"""Storage backends for workflow state.

Phase 1: SQLite (aiosqlite) — embedded, zero-config default.
Phase 2: PostgreSQL (asyncpg) — for multi-tenant production use.
"""

from deepflow.storage.sqlite import SQLiteStateStore

__all__ = ["SQLiteStateStore"]
