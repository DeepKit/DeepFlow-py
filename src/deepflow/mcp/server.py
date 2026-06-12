"""MCP Server — exposes DeepFlow workflows and contracts as MCP tools.

Phase 2 module.  Wraps the MCP JSON-RPC protocol handler.

Registered tools:
  deepflow_run_workflow   — run a workflow and return the result
  deepflow_list_workflows — list available workflow definitions
  deepflow_register_contract — register a new contract
  deepflow_validate       — validate an artifact against a contract

Registered resources:
  deepflow://workflows/{id}   — workflow definition JSON
  deepflow://contracts/{name} — contract definition JSON

Registered prompts:
  deepflow://prompts/clinical-note — clinical note generation template
"""

from __future__ import annotations

import json
import sys
from typing import Any

from deepflow.mcp.types import (
    JSONRPCError,
    JSONRPCErrorResponse,
    JSONRPCRequest,
    JSONRPCResponse,
    MCPCapability,
    MCPClientCapabilities,
    MCPImplementation,
    MCPPrompt,
    MCPPromptArgument,
    MCPResource,
    MCPTool,
    MCPToolInputProperty,
    MCPToolInputSchema,
)
from deepflow.mcp.transport import StdioTransport, Transport


# ---------------------------------------------------------------------------
# MCP Server
# ---------------------------------------------------------------------------


class MCPServer:
    """Model Context Protocol server for DeepFlow.

    Usage::

        server = MCPServer(name="deepflow", version="0.1.0")
        # Register tools/prompts/resources
        server.register_tool(MCPTool(name="deepflow_run_workflow", ...))
        # Start serving
        await server.serve_stdio()
    """

    def __init__(
        self,
        name: str = "deepflow",
        version: str = "0.1.0",
        *,
        transport: Transport | None = None,
    ) -> None:
        self.implementation = MCPImplementation(name=name, version=version)
        self.transport = transport or StdioTransport()
        self._tools: dict[str, MCPTool] = {}
        self._resources: dict[str, MCPResource] = {}
        self._prompts: dict[str, MCPPrompt] = {}
        self._handlers: dict[str, Any] = {}
        self._initialized = False

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register_tool(self, tool: MCPTool, handler: Any = None) -> None:
        self._tools[tool.name] = tool
        if handler is not None:
            self._handlers[f"tools/call/{tool.name}"] = handler

    def register_resource(self, resource: MCPResource) -> None:
        self._resources[resource.uri] = resource

    def register_prompt(self, prompt: MCPPrompt, handler: Any = None) -> None:
        self._prompts[prompt.name] = prompt
        if handler is not None:
            self._handlers[f"prompts/get/{prompt.name}"] = handler

    # ------------------------------------------------------------------
    # Default DeepFlow tools
    # ------------------------------------------------------------------

    def register_default_tools(self) -> None:
        """Register the standard DeepFlow MCP tools."""
        # deepflow_run_workflow
        run_wf_tool = MCPTool(
            name="deepflow_run_workflow",
            description="Run a DeepFlow workflow and return the result (output, validation, seal).",
            input_schema=MCPToolInputSchema(
                properties=[
                    MCPToolInputProperty(name="workflow_id", type="string", description="Workflow ID"),
                    MCPToolInputProperty(name="input", type="object", description="Workflow input dict"),
                    MCPToolInputProperty(name="llm_backend", type="string", description="openai or claude", required=False),
                ],
                required=["workflow_id", "input"],
            ),
        )
        self.register_tool(run_wf_tool, handler=self._handle_run_workflow)

        # deepflow_list_workflows
        list_wf = MCPTool(
            name="deepflow_list_workflows",
            description="List available workflow definitions.",
            input_schema=MCPToolInputSchema(
                properties=[
                    MCPToolInputProperty(name="tenant_id", type="string", required=False),
                ],
            ),
        )
        self.register_tool(list_wf, handler=self._handle_list_workflows)

        # deepflow_register_contract
        reg_contract = MCPTool(
            name="deepflow_register_contract",
            description="Register a new output contract for AI artifacts.",
            input_schema=MCPToolInputSchema(
                properties=[
                    MCPToolInputProperty(name="name", type="string", description="Contract name"),
                    MCPToolInputProperty(name="schema", type="object", description="JSON-Schema-compatible dict"),
                    MCPToolInputProperty(name="must_not_change", type="array", description="Field paths that must not change", required=False),
                ],
                required=["name", "schema"],
            ),
        )
        self.register_tool(reg_contract, handler=self._handle_register_contract)

        # deepflow_validate
        validate_tool = MCPTool(
            name="deepflow_validate",
            description="Validate an artifact against a registered contract.",
            input_schema=MCPToolInputSchema(
                properties=[
                    MCPToolInputProperty(name="contract_name", type="string"),
                    MCPToolInputProperty(name="artifact", type="object"),
                    MCPToolInputProperty(name="input_snapshot", type="object", required=False),
                ],
                required=["contract_name", "artifact"],
            ),
        )
        self.register_tool(validate_tool, handler=self._handle_validate)

    def register_default_resources(self) -> None:
        """Register the standard DeepFlow MCP resources."""
        self._resources["deepflow://version"] = MCPResource(
            uri="deepflow://version",
            name="DeepFlow Version",
            description="DeepFlow engine version and ODD methodology info",
            mime_type="application/json",
        )
        self._resources["deepflow://contracts"] = MCPResource(
            uri="deepflow://contracts",
            name="Registered Contracts",
            description="List of all registered output contracts",
            mime_type="application/json",
        )

    def register_default_prompts(self) -> None:
        """Register the standard DeepFlow MCP prompts."""
        clinical_prompt = MCPPrompt(
            name="clinical-discharge-summary",
            description="Generate a HIPAA-governed discharge summary with ODD-min contract validation.",
            arguments=[
                MCPPromptArgument(name="patient_data", description="Structured patient data (JSON)", required=True),
                MCPPromptArgument(name="physician", description="Discharging physician name", required=False),
            ],
        )
        self._prompts["clinical-discharge-summary"] = clinical_prompt

    # ------------------------------------------------------------------
    # Default tool handlers (no-op stubs — replace with real integration)
    # ------------------------------------------------------------------

    async def _handle_run_workflow(self, params: dict[str, Any]) -> dict[str, Any]:
        wf_id = params.get("workflow_id", "")
        input_data = params.get("input", {})
        return {
            "workflow_id": wf_id,
            "status": "not_implemented",
            "message": "Run workflow via Python API or HTTP endpoint (Phase 2+)",
            "input_received": input_data,
        }

    async def _handle_list_workflows(self, params: dict[str, Any]) -> dict[str, Any]:
        return {"workflows": [], "message": "Workflow registry not yet connected"}

    async def _handle_register_contract(self, params: dict[str, Any]) -> dict[str, Any]:
        return {"contract": params.get("name", ""), "status": "registered"}

    async def _handle_validate(self, params: dict[str, Any]) -> dict[str, Any]:
        return {"contract": params.get("contract_name", ""), "status": "pass", "violations": []}

    # ------------------------------------------------------------------
    # JSON-RPC method router
    # ------------------------------------------------------------------

    async def handle_request(self, req: JSONRPCRequest) -> JSONRPCResponse | JSONRPCErrorResponse:
        """Route an incoming JSON-RPC request to the appropriate handler."""
        method = req.method
        params = req.params or {}

        # MCP lifecycle methods
        if method == "initialize":
            return JSONRPCResponse(
                id=req.id,
                result={
                    "protocolVersion": "2024-11-05",
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                        "prompts": {"listChanged": False},
                    },
                    "serverInfo": self.implementation.to_dict(),
                },
            )

        if method == "initialized":
            self._initialized = True
            return JSONRPCResponse(id=req.id, result={})

        if method == "shutdown":
            return JSONRPCResponse(id=req.id, result={})

        if method == "exit":
            return JSONRPCResponse(id=req.id, result={})

        # Tool listing
        if method == "tools/list":
            return JSONRPCResponse(
                id=req.id,
                result={"tools": [t.to_dict() for t in self._tools.values()]},
            )

        # Tool call
        if method.startswith("tools/call/"):
            tool_name = method[len("tools/call/"):]
            handler_key = f"tools/call/{tool_name}"
            if handler_key in self._handlers:
                result = await self._handlers[handler_key](params)
                return JSONRPCResponse(
                    id=req.id,
                    result={
                        "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                        "isError": False,
                    },
                )
            return JSONRPCErrorResponse(
                id=req.id,
                error=JSONRPCError(
                    code=-32601,
                    message=f"Tool not found: {tool_name}",
                ),
            )

        # Resource listing
        if method == "resources/list":
            return JSONRPCResponse(
                id=req.id,
                result={"resources": [r.to_dict() for r in self._resources.values()]},
            )

        # Resource read
        if method.startswith("resources/read/"):
            uri = method[len("resources/read/"):]
            if uri in self._resources:
                res = self._resources[uri]
                return JSONRPCResponse(
                    id=req.id,
                    result={"contents": [MCPResourceContents(uri=uri, text=json.dumps({}), mime_type=res.mime_type).to_dict()]},
                )
            return JSONRPCErrorResponse(
                id=req.id,
                error=JSONRPCError(code=-32002, message=f"Resource not found: {uri}"),
            )

        # Prompt listing
        if method == "prompts/list":
            return JSONRPCResponse(
                id=req.id,
                result={"prompts": [p.to_dict() for p in self._prompts.values()]},
            )

        # Unknown method
        return JSONRPCErrorResponse(
            id=req.id,
            error=JSONRPCError(code=-32601, message=f"Method not found: {method}"),
        )

    # ------------------------------------------------------------------
    # Serve
    # ------------------------------------------------------------------

    async def serve_stdio(self) -> None:
        """Read JSON-RPC from stdin, write to stdout. Blocks until EOF."""
        while True:
            try:
                raw = await self.transport.receive()
                if not raw:
                    break
                if "error" in raw:
                    # Already an error dict — send it back
                    await self.transport.send(raw)
                    continue
                req = JSONRPCRequest(**raw)
                resp = await self.handle_request(req)
                await self.transport.send(
                    json.loads(json.dumps(resp, default=lambda o: o.__dict__))
                )
            except (EOFError, KeyboardInterrupt):
                break
            except Exception as exc:
                await self.transport.send(
                    JSONRPCErrorResponse(
                        id=None,
                        error=JSONRPCError(code=-32603, message=str(exc)),
                    ).__dict__
                )
