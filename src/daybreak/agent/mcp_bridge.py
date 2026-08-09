"""Bridges local MCP servers (Oura, Calendar, ...) into Claude tool-use.

The orchestrator doesn't know or care that "get_sleep_summary" lives behind
MCP — it just sees a flat list of Anthropic-shaped tool definitions and calls
`bridge.call_tool(name, args)`. Adding a new data source later means adding
one entry to `_SERVERS` below; nothing about the agent loop changes.
"""

from __future__ import annotations

import os
import sys
from contextlib import AsyncExitStack
from typing import Self

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# server_key -> module that exposes a FastMCP `mcp` instance runnable via `python -m`
_SERVERS: dict[str, str] = {
    "oura": "daybreak.integrations.oura.mcp_server",
    "calendar": "daybreak.integrations.calendar.mcp_server",
}


class MCPToolBridge:
    def __init__(self, servers: dict[str, str] | None = None) -> None:
        self._servers = servers or _SERVERS
        self._stack = AsyncExitStack()
        self._sessions: dict[str, ClientSession] = {}
        self._tool_to_server: dict[str, str] = {}

    async def __aenter__(self) -> Self:
        for key, module in self._servers.items():
            # MCP's stdio_client only forwards a small safe-env allowlist by default,
            # which drops our own config (DAYBREAK_MOCK, OURA_PERSONAL_ACCESS_TOKEN,
            # APPLE_ICLOUD_*, ...). Pass the full parent environment through explicitly
            # so the spawned server sees the same configuration as the orchestrator.
            params = StdioServerParameters(
                command=sys.executable, args=["-m", module], env=os.environ.copy()
            )
            read, write = await self._stack.enter_async_context(stdio_client(params))
            session = await self._stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            self._sessions[key] = session
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self._stack.aclose()

    async def list_tools(self) -> list[dict]:
        """Anthropic-shaped tool definitions, namespaced as '<server>__<tool>'."""
        tools: list[dict] = []
        for key, session in self._sessions.items():
            result = await session.list_tools()
            for tool in result.tools:
                namespaced = f"{key}__{tool.name}"
                self._tool_to_server[namespaced] = key
                tools.append(
                    {
                        "name": namespaced,
                        "description": tool.description or "",
                        "input_schema": tool.inputSchema,
                    }
                )
        return tools

    async def call_tool(self, namespaced_name: str, arguments: dict) -> str:
        server_key = self._tool_to_server.get(namespaced_name)
        if server_key is None:
            raise ValueError(f"Unknown tool: {namespaced_name}")
        _, tool_name = namespaced_name.split("__", 1)
        session = self._sessions[server_key]
        result = await session.call_tool(tool_name, arguments)
        if result.isError:
            return f"ERROR calling {namespaced_name}: {result.content}"
        parts = [block.text for block in result.content if getattr(block, "type", None) == "text"]
        return "\n".join(parts) if parts else str(result.content)
