"""MCP protocol types (Model Context Protocol 2024-11-05).

JSON-RPC 2.0 message types, capability declarations, and data models.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# JSON-RPC 2.0 base
# ---------------------------------------------------------------------------


@dataclass
class JSONRPCRequest:
    """A JSON-RPC 2.0 request."""

    jsonrpc: str = "2.0"
    id: int | str | None = None
    method: str = ""
    params: dict[str, Any] | list[Any] | None = None


@dataclass
class JSONRPCResponse:
    """A JSON-RPC 2.0 response (success)."""

    jsonrpc: str = "2.0"
    id: int | str | None = None
    result: Any = None


@dataclass
class JSONRPCError:
    """A JSON-RPC 2.0 error object."""

    code: int = 0
    message: str = ""
    data: Any = None


@dataclass
class JSONRPCErrorResponse:
    """A JSON-RPC 2.0 error response."""

    jsonrpc: str = "2.0"
    id: int | str | None = None
    error: JSONRPCError = field(default_factory=JSONRPCError)


# ---------------------------------------------------------------------------
# MCP protocol types
# ---------------------------------------------------------------------------


class MCPCapability(str, Enum):
    """Top-level capability categories."""

    PROMPTS = "prompts"
    RESOURCES = "resources"
    TOOLS = "tools"
    LOGGING = "logging"
    SAMPLING = "sampling"


@dataclass
class MCPImplementation:
    """Server or client implementation info."""

    name: str = "deepflow"
    version: str = "0.1.0"

    def to_dict(self) -> dict[str, str]:
        return {"name": self.name, "version": self.version}


@dataclass
class MCPClientCapabilities:
    """Capabilities the client announces."""

    experimental: dict[str, Any] = field(default_factory=dict)
    sampling: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if self.experimental:
            d["experimental"] = self.experimental
        if self.sampling:
            d["sampling"] = self.sampling
        return d


@dataclass
class MCPToolInputProperty:
    """One property in a tool's input schema."""

    name: str
    type: str = "string"  # JSON Schema type
    description: str = ""
    required: bool = False
    enum: list[Any] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"type": self.type, "description": self.description}
        if self.required:
            d["required"] = True
        if self.enum:
            d["enum"] = self.enum
        return d


@dataclass
class MCPToolInputSchema:
    """JSON Schema for a tool's input parameters."""

    type: str = "object"
    properties: list[MCPToolInputProperty] = field(default_factory=list)
    required: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "properties": {p.name: p.to_dict() for p in self.properties},
            "required": self.required,
        }


@dataclass
class MCPTool:
    """An MCP tool — a callable function exposed to MCP clients."""

    name: str
    description: str = ""
    input_schema: MCPToolInputSchema = field(default_factory=MCPToolInputSchema)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema.to_dict(),
        }


@dataclass
class MCPResourceContents:
    """Content of an MCP resource."""

    uri: str
    mime_type: str = "text/plain"
    text: str = ""
    blob: str = ""  # base64-encoded binary

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"uri": self.uri, "mimeType": self.mime_type}
        if self.text:
            d["text"] = self.text
        if self.blob:
            d["blob"] = self.blob
        return d


@dataclass
class MCPResource:
    """An MCP resource — data the server exposes."""

    uri: str
    name: str = ""
    description: str = ""
    mime_type: str = "text/plain"

    def to_dict(self) -> dict[str, Any]:
        return {
            "uri": self.uri,
            "name": self.name,
            "description": self.description,
            "mimeType": self.mime_type,
        }


@dataclass
class MCPPromptArgument:
    """An argument for an MCP prompt template."""

    name: str
    description: str = ""
    required: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "required": self.required}


@dataclass
class MCPPrompt:
    """An MCP prompt — a reusable prompt template."""

    name: str
    description: str = ""
    arguments: list[MCPPromptArgument] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "arguments": [a.to_dict() for a in self.arguments],
        }
