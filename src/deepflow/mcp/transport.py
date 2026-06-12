"""MCP transport layer — stdio and HTTP."""

from __future__ import annotations

import json
import sys
from abc import ABC, abstractmethod
from typing import Any


class Transport(ABC):
    """Abstract transport for MCP messages."""

    @abstractmethod
    async def send(self, message: dict[str, Any]) -> None:
        ...

    @abstractmethod
    async def receive(self) -> dict[str, Any]:
        ...


class StdioTransport(Transport):
    """MCP stdio transport — reads/writes JSON-RPC on stdin/stdout.

    This is the transport used when DeepFlow runs as an MCP server
    inside Claude Desktop, Cursor, Windsurf, or other MCP-aware clients.
    """

    async def send(self, message: dict[str, Any]) -> None:
        line = json.dumps(message, ensure_ascii=False)
        sys.stdout.write(line + "\n")
        sys.stdout.flush()

    async def receive(self) -> dict[str, Any]:
        line = sys.stdin.readline()
        if not line:
            return {}
        try:
            return json.loads(line.strip())
        except json.JSONDecodeError:
            return {"error": {"code": -32700, "message": "Parse error"}}


class HTTPTransport(Transport):
    """MCP HTTP transport — JSON-RPC over HTTP (SSE for server→client)."""

    def __init__(self, host: str = "0.0.0.0", port: int = 9090) -> None:
        self.host = host
        self.port = port
        self._queue: list[dict[str, Any]] = []

    async def send(self, message: dict[str, Any]) -> None:
        self._queue.append(message)

    async def receive(self) -> dict[str, Any]:
        # Blocking read from HTTP request body (in practice, handled by
        # the HTTP server framework; this is a stub for Phase 2).
        raise NotImplementedError("HTTPTransport.receive requires an HTTP server")
