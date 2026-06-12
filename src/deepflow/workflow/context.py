"""WorkflowContext — variable scope management.

Maps Delphi's TVariableScope (global/workflow/step/input/output)
and TVariableValue to a Python nested-dict approach.
"""

from __future__ import annotations

import re
from typing import Any

# Template syntax: {{ vars.key }} or {{ steps.step_id.output.key }}
_TMPL_RE = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")


class Scope:
    """A single variable scope frame."""

    GLOBAL = "global"
    WORKFLOW = "workflow"
    STEP = "step"
    INPUT = "input"
    OUTPUT = "output"

    __slots__ = ("name", "data", "parent")

    def __init__(self, name: str, parent: Scope | None = None) -> None:
        self.name = name
        self.data: dict[str, Any] = {}
        self.parent = parent

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def has(self, key: str) -> bool:
        return key in self.data

    def all(self) -> dict[str, Any]:
        return dict(self.data)


class WorkflowContext:
    """Manages variable scoping for a workflow run.

    Scopes (from broad to narrow):
        global → workflow → step → input → output

    ``resolve(template)`` replaces ``{{ path.to.key }}`` references
    using values from the closest matching scope.

    Example::

        ctx = WorkflowContext("wf-001")
        ctx.input.set("text", "hello world")
        ctx.workflow.set("retry_count", 0)
        assert ctx.resolve("{{ input.text }}") == "hello world"
    """

    def __init__(self, workflow_id: str) -> None:
        self.workflow_id = workflow_id
        self.global_ = Scope(Scope.GLOBAL)
        self.workflow = Scope(Scope.WORKFLOW, parent=self.global_)
        self.step = Scope(Scope.STEP, parent=self.workflow)
        self.input = Scope(Scope.INPUT, parent=self.step)
        self.output = Scope(Scope.OUTPUT, parent=self.input)

        # Ordered for iteration (narrowest first for resolve)
        self._scopes: list[Scope] = [
            self.output,
            self.step,
            self.workflow,
            self.global_,
        ]

    def set(self, key: str, value: Any, scope: str = Scope.WORKFLOW) -> None:
        target = getattr(self, scope, self.workflow)
        target.set(key, value)

    def get(self, key: str, default: Any = None) -> Any:
        for s in self._scopes:
            if s.has(key):
                return s.get(key)
        return default

    def resolve(self, template: str) -> str:
        """Replace all ``{{ path }}`` references in *template* with values."""

        def _replace(m: re.Match[str]) -> str:
            path = m.group(1)
            val = self._resolve_path(path)
            if val is None:
                return m.group(0)  # leave unresolved as-is
            return str(val)

        return _TMPL_RE.sub(_replace, template)

    def resolve_dict(self, d: dict[str, Any]) -> dict[str, Any]:
        """Recursively resolve templates in a dict."""

        def _walk(obj: Any) -> Any:
            if isinstance(obj, str):
                return self.resolve(obj)
            if isinstance(obj, dict):
                return {k: _walk(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [_walk(i) for i in obj]
            return obj

        return _walk(d)

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-safe snapshot of all scope values."""
        result: dict[str, Any] = {}
        for s in self._scopes:
            result[s.name] = dict(s.all())
        return result

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _resolve_path(self, path: str) -> Any:
        """Resolve a dot-path like ``vars.key`` or ``steps.s1.output.key``."""
        parts = path.split(".")
        if parts[0] == "input":
            rest = ".".join(parts[1:])
            return self._walk(self.input.data, rest)
        if parts[0] == "output":
            rest = ".".join(parts[1:])
            return self._walk(self.output.data, rest)
        if parts[0] == "vars":
            rest = ".".join(parts[1:])
            for s in self._scopes:
                v = self._walk(s.data, rest)
                if v is not None:
                    return v
            return None
        # bare key lookup across all scopes
        for s in self._scopes:
            if parts[0] in s.data:
                return self._walk(s.data[parts[0]], ".".join(parts[1:]))
        return None

    @staticmethod
    def _walk(node: Any, path: str) -> Any:
        if not path:
            return node
        parts = path.split(".")
        cur: Any = node
        for p in parts:
            if cur is None:
                return None
            if isinstance(cur, dict):
                cur = cur.get(p)
            else:
                return None
        return cur
