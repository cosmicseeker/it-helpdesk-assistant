"""The helpdesk assistant: a Claude tool-calling loop over RAG, web search, date/time and MCP tools."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import anthropic

from helpdesk.config import settings
from helpdesk.tools.local_tools import KNOWLEDGE_BASE_TOOL, LocalToolbox, ToolInputError
from helpdesk.tools.mcp_bridge import McpBridge

WEB_SEARCH_TOOL = "web_search"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
REFUSAL_REPLY = "Sorry, I can't help with that request. Please contact the IT support team directly."
ROUND_LIMIT_REPLY = "I couldn't finish that request. Please try rephrasing it, or raise a support ticket."

SYSTEM_PROMPT = """You are the company's IT Helpdesk Assistant. Employees ask you about IT problems \
such as password resets, Wi-Fi and network connectivity, software installation, slow laptops, email, \
VPN, printers, malware and mobile devices.

How to use your tools:
- For common IT questions, call search_it_knowledge_base first and answer from the FAQ it returns.
- Call web_search when the employee asks for the latest or external information, names a specific \
product or version (for example Windows 11 or Outlook), or when the FAQ does not cover the problem.
- Call get_current_datetime whenever the date or time matters.
- Call create_support_ticket when the employee asks for a ticket. You need the employee's name, a short \
issue title and a description; ask for anything missing instead of inventing it. Pick a priority \
(Low, Medium, High) from the impact described, defaulting to Medium.
- Call check_ticket_status when the employee asks about a ticket ID such as IT-101.

How to answer:
- Give troubleshooting steps as a short numbered list.
- Say where the answer came from: the IT FAQ, a web search (cite the sources), or the ticket system.
- After creating or checking a ticket, show its ID, issue, priority and status.
- If a tool fails, tell the employee plainly and suggest raising a ticket."""


@dataclass
class ToolEvent:
    """A tool call made during a turn, for display in the UI."""

    name: str
    source: str
    input: dict[str, Any]
    output: str
    is_error: bool = False


@dataclass
class TurnResult:
    reply: str
    history: list[dict[str, Any]]
    tool_events: list[ToolEvent] = field(default_factory=list)


def _web_search_tool() -> dict[str, Any]:
    return {"type": "web_search_20260318", "name": WEB_SEARCH_TOOL, "max_uses": settings.web_search_max_uses}


def _web_results_summary(block: Any) -> tuple[str, bool]:
    content = block.content
    if isinstance(content, list):
        return json.dumps([{"title": r.title, "url": r.url} for r in content]), False
    return json.dumps({"error": getattr(content, "error_code", "unknown")}), True


class HelpdeskAssistant:
    def __init__(self, toolbox: LocalToolbox) -> None:
        self._toolbox = toolbox

    async def respond(self, history: list[dict[str, Any]], user_text: str) -> TurnResult:
        """Run one chat turn. Returns the reply and the updated history (the input list is not changed)."""
        messages = [*history, {"role": "user", "content": user_text}]
        events: list[ToolEvent] = []
        replies: list[str] = []
        pending_searches: dict[str, dict[str, Any]] = {}

        async with McpBridge(settings.mcp_url) as mcp, anthropic.AsyncAnthropic() as client:
            tools = [*self._toolbox.definitions, *await mcp.tool_definitions(), _web_search_tool()]

            for _ in range(settings.max_tool_rounds):
                response = await client.beta.messages.create(
                    model=settings.claude_model,
                    max_tokens=settings.claude_max_tokens,
                    system=SYSTEM_PROMPT,
                    tools=tools,
                    messages=messages,
                    output_config={"effort": settings.claude_effort},
                    betas=[FALLBACK_BETA],
                    fallbacks="default",
                )

                if response.stop_reason == "refusal":
                    return TurnResult(reply=REFUSAL_REPLY, history=list(history), tool_events=events)

                messages.append({"role": "assistant", "content": response.content})
                tool_calls = []
                for block in response.content:
                    if block.type == "text" and block.text.strip():
                        replies.append(block.text)
                    elif block.type == "server_tool_use":
                        pending_searches[block.id] = dict(block.input)
                    elif block.type == "web_search_tool_result":
                        output, failed = _web_results_summary(block)
                        query = pending_searches.pop(block.tool_use_id, {})
                        events.append(ToolEvent(WEB_SEARCH_TOOL, "Web search", query, output, failed))
                    elif block.type == "tool_use":
                        tool_calls.append(block)

                if response.stop_reason == "pause_turn":
                    continue
                if response.stop_reason != "tool_use":
                    return TurnResult(reply="\n\n".join(replies), history=messages, tool_events=events)

                results = [await self._run_tool(mcp, call, events) for call in tool_calls]
                messages.append({"role": "user", "content": results})

        return TurnResult(reply=ROUND_LIMIT_REPLY, history=list(history), tool_events=events)

    async def _run_tool(self, mcp: McpBridge, call: Any, events: list[ToolEvent]) -> dict[str, Any]:
        tool_input = dict(call.input) if isinstance(call.input, dict) else {}
        if self._toolbox.handles(call.name):
            source = "IT FAQ (RAG)" if call.name == KNOWLEDGE_BASE_TOOL else "Local tool"
            try:
                output, is_error = self._toolbox.run(call.name, tool_input), False
            except ToolInputError as exc:
                output, is_error = str(exc), True
        elif mcp.handles(call.name):
            source = "MCP server"
            output, is_error = await mcp.call(call.name, tool_input)
        else:
            source, output, is_error = "Unknown", f"Unknown tool: {call.name}", True

        events.append(ToolEvent(call.name, source, tool_input, output, is_error))
        return {"type": "tool_result", "tool_use_id": call.id, "content": output, "is_error": is_error}
