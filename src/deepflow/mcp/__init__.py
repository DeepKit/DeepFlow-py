"""Model Context Protocol (MCP) support for DeepFlow.

Implements the MCP 2024-11-05 specification, exposing DeepFlow workflows
and contracts as MCP Tools, Resources, and Prompts.

Transport: stdio (default) or HTTP (SSE).
Protocol: JSON-RPC 2.0.

Usage (stdio — for integration with Claude Desktop, Cursor, etc.)::

    from deepflow.mcp.server import MCPServer
    server = MCPServer(name="deepflow", version="0.1.0")
    server.serve_stdio()   # blocks, reads/writes JSON-RPC on stdin/stdout

Usage (HTTP — for programmatic access)::

    from deepflow.mcp.server import MCPServer
    server = MCPServer(name="deepflow", version="0.1.0")
    await server.serve_http(host="0.0.0.0", port=9090)

MCP clients (Claude Desktop, etc.) connect via stdio; the server registers
tools like `deepflow_run_workflow`, `deepflow_list_workflows`, etc.
"""

from __future__ import annotations

from deepflow.mcp.types import (
    MCPCapability,
    MCPClientCapabilities,
    MCPImplementation,
    MCPPrompt,
    MCPPromptArgument,
    MCPResource,
    MCPResourceContents,
    MCPTool,
    MCPToolInputSchema,
    MCPToolInputProperty,
)
from deepflow.mcp.server import MCPServer
from deepflow.mcp.transport import StdioTransport, HTTPTransport

__all__ = [
    # Server
    "MCPServer",
    # Transport
    "StdioTransport",
    "HTTPTransport",
    # Types
    "MCPImplementation",
    "MCPClientCapabilities",
    "MCPCapability",
    "MCPTool",
    "MCPToolInputSchema",
    "MCPToolInputProperty",
    "MCPResource",
    "MCPResourceContents",
    "MCPPrompt",
    "MCPPromptArgument",
]
