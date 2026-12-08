"""Client for the IT Helpdesk MCP Server: lists its tools and calls them."""

from __future__ import annotations

import json
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


class McpUnavailableError(RuntimeError):
    """Raised when the MCP server cannot be reached."""


class McpBridge:
    """Async context manager holding one MCP session for the duration of a chat turn."""

    def __init__(self, url: str) -> None:
        self._url = url
        self._stack = AsyncExitStack()
        self._session: ClientSession | None = None
        self._tool_names: set[str] = set()

    async def __aenter__(self) -> "McpBridge":
        try:
            read, write, _ = await self._stack.enter_async_context(streamablehttp_client(self._url))
            self._session = await self._stack.enter_async_context(ClientSession(read, write))
            await self._session.initialize()
        except Exception as exc:  # connection failures surface as many transport-specific types
            await self._stack.aclose()
            raise McpUnavailableError(f"Cannot reach the IT Helpdesk MCP Server at {self._url}.") from exc
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self._stack.aclose()

    async def tool_definitions(self) -> list[dict[str, Any]]:
        """Return the server's tools as Claude tool definitions, sorted by name for a stable request."""
        listed = await self._require_session().list_tools()
        tools = sorted(listed.tools, key=lambda t: t.name)
        self._tool_names = {t.name for t in tools}
        return [
            {"name": t.name, "description": t.description or t.name, "input_schema": t.inputSchema}
            for t in tools
        ]

    def handles(self, name: str) -> bool:
        return name in self._tool_names

    async def call(self, name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        """Call an MCP tool. Returns (result text, is_error)."""
        result = await self._require_session().call_tool(name, arguments)
        text = "\n".join(block.text for block in result.content if getattr(block, "text", None))
        return text, bool(result.isError) or _reports_failure(text)

    def _require_session(self) -> ClientSession:
        if self._session is None:
            raise McpUnavailableError("MCP session is not open.")
        return self._session


def _reports_failure(text: str) -> bool:
    """The helpdesk tools return {"ok": false, ...} for rejected requests."""
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return False
    return isinstance(payload, dict) and payload.get("ok") is False
