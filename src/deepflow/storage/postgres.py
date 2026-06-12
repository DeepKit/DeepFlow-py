"""PostgreSQLStateStore — async PostgreSQL persistence for workflow state.

Phase 2 module.  Requires: pip install deepflow[postgres]
Uses asyncpg for native async PG access.

Schema mirrors SQLiteStateStore but with PG-native types.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

from deepflow.workflow.state import InstanceStatus, WorkflowInstance, WorkflowSnapshot

# Schema as a single DDL string — executed once per database
_PG_SCHEMA_DDL = """

CREATE TABLE IF NOT EXISTS workflow_instances (
    instance_id      VARCHAR(64) PRIMARY KEY,
    workflow_id      VARCHAR(128) NOT NULL,
    workflow_version VARCHAR(32)  NOT NULL DEFAULT '1.0',
    status           VARCHAR(32)  NOT NULL,
    current_step_id  VARCHAR(128) DEFAULT '',
    current_step_index INTEGER    DEFAULT 0,
    input            JSONB        DEFAULT '{}',
    output           JSONB        DEFAULT '{}',
    error_code       VARCHAR(64)  DEFAULT '',
    error_message    TEXT         DEFAULT '',
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    completed_at     TIMESTAMPTZ  DEFAULT NULL,
    user_id          VARCHAR(128) DEFAULT '',
    correlation_id   VARCHAR(128) DEFAULT '',
    metadata         JSONB        DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS workflow_snapshots (
    instance_id      VARCHAR(64)  NOT NULL,
    version          INTEGER      NOT NULL,
    step_id          VARCHAR(128) DEFAULT '',
    step_index       INTEGER      DEFAULT 0,
    context_json     JSONB        DEFAULT '{}',
    cursor_json      JSONB        DEFAULT '{}',
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (instance_id, version)
);

CREATE INDEX IF NOT EXISTS idx_instances_workflow_id
    ON workflow_instances (workflow_id);
CREATE INDEX IF NOT EXISTS idx_instances_status
    ON workflow_instances (status);
CREATE INDEX IF NOT EXISTS idx_instances_user_id
    ON workflow_instances (user_id);
"""


class PostgreSQLStateStore:
    """Async PostgreSQL persistence for workflow state.

    Requires: ``pip install deepflow[postgres]`` (pulls in asyncpg).

    Usage::

        store = PostgreSQLStateStore(
            dsn="postgresql://user:pass@localhost:5432/deepflow"
        )
        await store.open()
        await store.save_instance(instance)
        inst = await store.load_instance("wf-001")
        await store.close()

    The DSN format follows libpq:
        postgresql://[user[:password]@][host[:port]][/dbname][?param=value]
    """

    def __init__(self, dsn: str, *, schema: str = "public") -> None:
        self.dsn = dsn
        self.schema = schema
        self._pool: Any = None  # asyncpg.Pool

    async def open(self) -> None:
        try:
            import asyncpg
        except ImportError as exc:
            raise ImportError(
                "PostgreSQLStateStore requires asyncpg. "
                "Install with: pip install deepflow[postgres]"
            ) from exc

        self._pool = await asyncpg.create_pool(
            self.dsn,
            min_size=2,
            max_size=10,
            command_timeout=30,
        )
        # Create schema if needed
        await self._pool.execute(f'CREATE SCHEMA IF NOT EXISTS "{self.schema}"')
        await self._pool.execute(_PG_SCHEMA_DDL.replace("CREATE TABLE", f'CREATE TABLE IF NOT EXISTS "{self.schema}".', 1))

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    async def save_instance(self, instance: WorkflowInstance) -> None:
        assert self._pool is not None
        now = time.time()
        instance.updated_at = now
        if instance.status in (
            InstanceStatus.COMPLETED,
            InstanceStatus.FAILED,
            InstanceStatus.CANCELLED,
        ) and not instance.completed_at:
            instance.completed_at = now
        await self._pool.execute(
            """INSERT INTO workflow_instances
               (instance_id, workflow_id, workflow_version, status,
                current_step_id, current_step_index, input, output,
                error_code, error_message, created_at, updated_at,
                completed_at, user_id, correlation_id, metadata)
               VALUES ($1,$2,$3,$4,$5,$6,$7::jsonb,$8::jsonb,$9,$10,
                       to_timestamp($11),to_timestamp($12),to_timestamp($13),$14,$15,$16::jsonb)
               ON CONFLICT (instance_id) DO UPDATE SET
               status = EXCLUDED.status,
               current_step_id = EXCLUDED.current_step_id,
               current_step_index = EXCLUDED.current_step_index,
               output = EXCLUDED.output,
               error_code = EXCLUDED.error_code,
               error_message = EXCLUDED.error_message,
               updated_at = EXCLUDED.updated_at,
               completed_at = EXCLUDED.completed_at""",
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
        )

    async def load_instance(self, instance_id: str) -> WorkflowInstance | None:
        assert self._pool is not None
        row = await self._pool.fetchrow(
            "SELECT * FROM workflow_instances WHERE instance_id = $1", instance_id
        )
        if row is None:
            return None
        return self._row_to_instance(row)

    async def list_instances(
        self,
        workflow_id: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[WorkflowInstance]:
        assert self._pool is not None
        conditions: list[str] = []
        params: list[Any] = []
        if workflow_id:
            conditions.append("workflow_id = $" + str(len(params) + 1))
            params.append(workflow_id)
        if status:
            conditions.append("status = $" + str(len(params) + 1))
            params.append(status)
        where = " AND ".join(conditions) if conditions else "TRUE"
        sql = f"SELECT * FROM workflow_instances WHERE {where} ORDER BY created_at DESC LIMIT ${len(params) + 1}"
        params.append(limit)
        rows = await self._pool.fetch(sql, *params)
        return [self._row_to_instance(r) for r in rows]

    async def save_snapshot(self, snapshot: WorkflowSnapshot) -> None:
        assert self._pool is not None
        await self._pool.execute(
            """INSERT INTO workflow_snapshots
               (instance_id, version, step_id, step_index, context_json, cursor_json, created_at)
               VALUES ($1,$2,$3,$4,$5::jsonb,$6::jsonb,to_timestamp($7))
               ON CONFLICT (instance_id, version) DO UPDATE SET
               context_json = EXCLUDED.context_json,
               cursor_json = EXCLUDED.cursor_json""",
            snapshot.instance_id,
            snapshot.version,
            snapshot.step_id,
            snapshot.step_index,
            json.dumps(snapshot.context_snapshot),
            json.dumps(snapshot.cursor_snapshot),
            snapshot.created_at,
        )

    async def load_snapshots(self, instance_id: str) -> list[WorkflowSnapshot]:
        assert self._pool is not None
        rows = await self._pool.fetch(
            "SELECT * FROM workflow_snapshots WHERE instance_id = $1 ORDER BY version",
            instance_id,
        )
        return [
            WorkflowSnapshot(
                instance_id=r["instance_id"],
                version=r["version"],
                step_id=r["step_id"],
                step_index=r["step_index"],
                context_snapshot=json.loads(r["context_json"]),
                cursor_snapshot=json.loads(r["cursor_json"]),
                created_at=r["created_at"].timestamp() if hasattr(r["created_at"], "timestamp") else r["created_at"],
            )
            for r in rows
        ]

    async def delete_instance(self, instance_id: str) -> None:
        assert self._pool is not None
        await self._pool.execute(
            "DELETE FROM workflow_instances WHERE instance_id = $1", instance_id
        )
        await self._pool.execute(
            "DELETE FROM workflow_snapshots WHERE instance_id = $1", instance_id
        )

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_instance(row: Any) -> WorkflowInstance:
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
            created_at=row["created_at"].timestamp() if hasattr(row["created_at"], "timestamp") else float(row["created_at"]),
            updated_at=row["updated_at"].timestamp() if hasattr(row["updated_at"], "timestamp") else float(row["updated_at"]),
            completed_at=row["completed_at"].timestamp() if row["completed_at"] and hasattr(row["completed_at"], "timestamp") else (float(row["completed_at"]) if row["completed_at"] else 0.0),
            user_id=row["user_id"],
            correlation_id=row["correlation_id"],
            metadata=json.loads(row["metadata"]),
        )
