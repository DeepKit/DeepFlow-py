"""Tests for SQLiteStateStore."""

from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

from deepflow import WorkflowInstance, InstanceStatus
from deepflow.storage.sqlite import SQLiteStateStore


@pytest.mark.asyncio
async def test_save_and_load_instance(tmp_path) -> None:
    store = SQLiteStateStore(tmp_path / "test.db")
    await store.open()
    try:
        inst = WorkflowInstance(
            instance_id="wf-001",
            workflow_id="summarize",
            status=InstanceStatus.COMPLETED,
            input={"text": "hello"},
            output={"text": "hi", "score": 0.9},
        )
        await store.save_instance(inst)
        loaded = await store.load_instance("wf-001")
        assert loaded is not None
        assert loaded.instance_id == "wf-001"
        assert loaded.status == InstanceStatus.COMPLETED
        assert loaded.input == {"text": "hello"}
        assert loaded.output == {"text": "hi", "score": 0.9}
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_list_instances(tmp_path) -> None:
    store = SQLiteStateStore(tmp_path / "test2.db")
    await store.open()
    try:
        for i in range(3):
            inst = WorkflowInstance(
                instance_id=f"wf-{i}",
                workflow_id="summarize",
                status=InstanceStatus.COMPLETED,
            )
            await store.save_instance(inst)
        all_insts = await store.list_instances(workflow_id="summarize")
        assert len(all_insts) == 3
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_delete_instance(tmp_path) -> None:
    store = SQLiteStateStore(tmp_path / "test3.db")
    await store.open()
    try:
        inst = WorkflowInstance(
            instance_id="to-delete",
            workflow_id="wf",
            status=InstanceStatus.FAILED,
        )
        await store.save_instance(inst)
        assert await store.load_instance("to-delete") is not None
        await store.delete_instance("to-delete")
        assert await store.load_instance("to-delete") is None
    finally:
        await store.close()
