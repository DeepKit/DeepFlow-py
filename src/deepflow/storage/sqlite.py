"""SQLiteStateStore — async SQLite persistence for workflow state.

Wraps aiosqlite.  Creates tables on first open.  Thread-safe via
per-connection transactions (aiosqlite runs in a single event loop).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from deepflow.workflow.state import InstanceStatus, WorkflowInstance, WorkflowSnapshot


_SCHEMA_STATEMENTS: list[str] = [
    """CREATE TABLE IF NOT EXISTS workflow_instances (
        instance_id      TEXT PRIMARY KEY,
        workflow_id      TEXT NOT NULL,
        workflow_version TEXT NOT NULL DEFAULT '1.0',
        status           TEXT NOT NULL,
        current_step_id  TEXT DEFAULT '',
        current_step_index INTEGER DEFAULT 0,
        input            TEXT DEFAULT '{}',
        output           TEXT DEFAULT '{}',
        error_code       TEXT DEFAULT '',
        error_message    TEXT DEFAULT '',
        created_at       REAL NOT NULL,
        updated_at       REAL NOT NULL,
        completed_at     REAL DEFAULT 0,
        user_id          TEXT DEFAULT '',
        correlation_id   TEXT DEFAULT '',
        metadata         TEXT DEFAULT '{}'
    )""",
    """CREATE TABLE IF NOT EXISTS workflow_snapshots (
        instance_id      TEXT NOT NULL,
        version          INTEGER NOT NULL,
        step_id          TEXT DEFAULT '',
        step_index       INTEGER DEFAULT 0,
        context_json     TEXT DEFAULT '{}',
        cursor_json      TEXT DEFAULT '{}',
        created_at       REAL NOT NULL,
        PRIMARY KEY (instance_id, version)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_instances_workflow_id ON workflow_instances (workflow_id)",
    "CREATE INDEX IF NOT EXISTS idx_instances_status ON workflow_instances (status)",
]


class SQLiteStateStore:
    """Async SQLite persistence for workflow state.

    Usage::

        store = SQLiteStateStore("deepflow.db")
        await store.open()
        await store.save_instance(instance)
        inst = await store.load_instance("wf-001")
        await store.close()
    """

    def __init__(self, path: str | Path = "deepflow.db") -> None:
        self.path = str(path)
        self._conn: Any = None  # aiosqlite Connection proxy

    async def open(self) -> None:
        import aiosqlite  # deferred import for lazy loading support

        conn = aiosqlite.connect(self.path)
        self._conn = await conn.__aenter__()
        for stmt in _SCHEMA_STATEMENTS:
            await self._conn.execute(stmt)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            try:
                # Close via the original context manager
                await self._conn.__aexit__(None, None, None)
            except Exception:
                pass
            self._conn = None

    async def save_instance(self, instance: WorkflowInstance) -> None:
        assert self._conn is not None
        now = time.time()
        instance.updated_at = now
        if instance.status in (InstanceStatus.COMPLETED, InstanceStatus.FAILED,
                                InstanceStatus.CANCELLED) and not instance.completed_at:
            instance.completed_at = now
        await self._conn.execute(
            """INSERT OR REPLACE INTO workflow_instances
               (instance_id, workflow_id, workflow_version, status,
                current_step_id, current_step_index, input, output,
                error_code, error_message, created_at, updated_at,
                completed_at, user_id, correlation_id, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                instance.instance_id,
                instance.workflow_id,
                instance.workflow_version,
                instance.status.value,
                instance.current_step_id,
                instance.current_step_index,
                json.dumps(instance.input),
                json.dumps(instance.output),
                instance.error_code,
                instance.error_message,
                instance.created_at,
                instance.updated_at,
                instance.completed_at,
                instance.user_id,
                instance.correlation_id,
                json.dumps(instance.metadata),
            ),
        )
        await self._conn.commit()

    async def load_instance(self, instance_id: str) -> WorkflowInstance | None:
        assert self._conn is not None
        async with self._conn.execute(
            "SELECT * FROM workflow_instances WHERE instance_id = ?", (instance_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        cols = [d[0] for d in (cur.description or [])]
        return self._row_to_instance(dict(zip(cols, row)))

    async def list_instances(
        self,
        workflow_id: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[WorkflowInstance]:
        assert self._conn is not None
        sql = "SELECT * FROM workflow_instances WHERE 1=1"
        params: list[Any] = []
        if workflow_id:
            sql += " AND workflow_id = ?"
            params.append(workflow_id)
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        async with self._conn.execute(sql, params) as cur:
            rows = await cur.fetchall()
            cols = [d[0] for d in cur.description or []]
        return [
            self._row_to_instance(dict(zip(cols, r))) for r in rows
        ]

    async def save_snapshot(self, snapshot: WorkflowSnapshot) -> None:
        assert self._conn is not None
        await self._conn.execute(
            """INSERT OR REPLACE INTO workflow_snapshots
               (instance_id, version, step_id, step_index, context_json, cursor_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                snapshot.instance_id,
                snapshot.version,
                snapshot.step_id,
                snapshot.step_index,
                json.dumps(snapshot.context_snapshot),
                json.dumps(snapshot.cursor_snapshot),
                snapshot.created_at,
            ),
        )
        await self._conn.commit()

    async def load_snapshots(self, instance_id: str) -> list[WorkflowSnapshot]:
        assert self._conn is not None
        async with self._conn.execute(
            "SELECT * FROM workflow_snapshots WHERE instance_id = ? ORDER BY version",
            (instance_id,),
        ) as cur:
            rows = await cur.fetchall()
        return [
            WorkflowSnapshot(
                instance_id=r["instance_id"],
                version=r["version"],
                step_id=r["step_id"],
                step_index=r["step_index"],
                context_snapshot=json.loads(r["context_json"]),
                cursor_snapshot=json.loads(r["cursor_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    async def delete_instance(self, instance_id: str) -> None:
        assert self._conn is not None
        await self._conn.execute(
            "DELETE FROM workflow_instances WHERE instance_id = ?", (instance_id,)
        )
        await self._conn.execute(
            "DELETE FROM workflow_snapshots WHERE instance_id = ?", (instance_id,)
        )
        await self._conn.commit()

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_instance(row: Any) -> WorkflowInstance:
        # aiosqlite.Row supports dict-like key access but is not itself a dict
        return WorkflowInstance(
            instance_id=row["instance_id"],
            workflow_id=row["workflow_id"],
            workflow_version=row["workflow_version"],
            status=InstanceStatus(row["status"]),
            current_step_id=row["current_step_id"],
            current_step_index=row["current_step_index"],
            input=json.loads(row["input"]),
            output=json.loads(row["output"]),
            error_code=row["error_code"],
            error_message=row["error_message"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            completed_at=row["completed_at"],
            user_id=row["user_id"],
            correlation_id=row["correlation_id"],
            metadata=json.loads(row["metadata"]),
        )
