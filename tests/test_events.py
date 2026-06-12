"""Tests for EventStore and AuditLogger."""

from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

from deepflow import Workflow
from deepflow.events import Event, EventStore, EventType
from deepflow.security import AuditLogger, AuditAction, AuditSeverity


class TestEventStore:
    def test_append_and_replay(self) -> None:
        store = EventStore()
        e1 = store.append(EventType.WORKFLOW_STARTED, "wf-1", data={"x": 1})
        e2 = store.append(EventType.STEP_COMPLETED, "wf-1", step_id="s1")
        e3 = store.append(EventType.WORKFLOW_COMPLETED, "wf-1")

        events = store.replay("wf-1")
        assert len(events) == 3
        assert events[0].event_type == EventType.WORKFLOW_STARTED
        assert events[-1].event_type == EventType.WORKFLOW_COMPLETED

    def test_replay_isolates_workflows(self) -> None:
        store = EventStore()
        store.append(EventType.WORKFLOW_STARTED, "wf-a")
        store.append(EventType.WORKFLOW_STARTED, "wf-b")
        assert len(store.replay("wf-a")) == 1
        assert len(store.replay("wf-b")) == 1

    def test_event_has_uuid(self) -> None:
        store = EventStore()
        e = store.append(EventType.STEP_STARTED, "wf-1")
        assert len(e.event_id) > 0

    def test_as_dict_roundtrip(self) -> None:
        store = EventStore()
        e = store.append(EventType.LLM_REQUEST, "wf-1", step_id="s1", data={"prompt": "hi"})
        d = e.as_dict()
        assert d["event_type"] == "llm.request"
        assert d["step_id"] == "s1"
        assert d["data"]["prompt"] == "hi"


class TestAuditLogger:
    def test_log_and_records(self) -> None:
        audit = AuditLogger("wf-1")
        audit.log(AuditAction.WORKFLOW_STARTED)
        audit.log(AuditAction.STEP_COMPLETED, step_id="s1", severity=AuditSeverity.INFO)
        assert len(audit.records) == 2
        assert audit.records[0].action == AuditAction.WORKFLOW_STARTED
        assert audit.records[1].step_id == "s1"

    def test_severity_defaults(self) -> None:
        audit = AuditLogger("wf-1")
        r = audit.log(AuditAction.LLM_ERROR, details={"error": "timeout"})
        assert r.severity == AuditSeverity.INFO  # default
        r2 = audit.log(AuditAction.LLM_ERROR, severity=AuditSeverity.ERROR)
        assert r2.severity == AuditSeverity.ERROR

    def test_as_dict(self) -> None:
        audit = AuditLogger("wf-1")
        r = audit.log(AuditAction.SEAL_CREATED, step_id="s3", seal_id="abc123")
        d = r.as_dict()
        assert d["action"] == "seal.created"
        assert d["step_id"] == "s3"
        assert d["details"]["seal_id"] == "abc123"
