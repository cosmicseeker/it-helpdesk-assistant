"""Tool-calling loop tests with a fake Claude client and fake MCP bridge (no network)."""

import asyncio
from types import SimpleNamespace

import pytest

from helpdesk import assistant as assistant_module
from helpdesk.assistant import REFUSAL_REPLY, HelpdeskAssistant


def text(value):
    return SimpleNamespace(type="text", text=value)


def tool_use(call_id, name, tool_input):
    return SimpleNamespace(type="tool_use", id=call_id, name=name, input=tool_input)


def response(stop_reason, *content):
    return SimpleNamespace(stop_reason=stop_reason, content=list(content))


class FakeClaude:
    def __init__(self, responses):
        self._responses = list(responses)
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        return self._responses.pop(0)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None


class FakeMcp:
    calls = []

    def __init__(self, _url):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None

    async def tool_definitions(self):
        return [{"name": "check_ticket_status", "description": "d", "input_schema": {"type": "object"}}]

    def handles(self, name):
        return name == "check_ticket_status"

    async def call(self, name, arguments):
        FakeMcp.calls.append((name, arguments))
        return '{"ok": true, "ticket": {"ticket_id": "IT-101", "status": "Open"}}', False


class FakeToolbox:
    definitions = [{"name": "get_current_datetime", "input_schema": {"type": "object"}}]

    def handles(self, name):
        return name == "get_current_datetime"

    def run(self, name, tool_input):
        return '{"iso": "2026-12-08T09:30:00+00:00"}'


@pytest.fixture
def wire(monkeypatch):
    def install(responses):
        fake = FakeClaude(responses)
        FakeMcp.calls = []
        monkeypatch.setattr(assistant_module, "McpBridge", FakeMcp)
        monkeypatch.setattr(assistant_module.anthropic, "AsyncAnthropic", lambda: fake)
        return fake

    return install


def test_routes_mcp_tool_call_and_returns_reply(wire):
    fake = wire([
        response("tool_use", tool_use("t1", "check_ticket_status", {"ticket_id": "IT-101"})),
        response("end_turn", text("Ticket IT-101 is Open.")),
    ])
    result = asyncio.run(HelpdeskAssistant(FakeToolbox()).respond([], "Check IT-101"))

    assert result.reply == "Ticket IT-101 is Open."
    assert FakeMcp.calls == [("check_ticket_status", {"ticket_id": "IT-101"})]
    assert [e.source for e in result.tool_events] == ["MCP server"]
    tool_result = fake.requests[1]["messages"][-1]["content"][0]
    assert tool_result["tool_use_id"] == "t1" and tool_result["is_error"] is False
    tool_names = [t["name"] for t in fake.requests[0]["tools"]]
    assert tool_names == ["get_current_datetime", "check_ticket_status", "web_search"]
    assert len(result.history) == 4


def test_runs_local_tool(wire):
    wire([
        response("tool_use", tool_use("t1", "get_current_datetime", {})),
        response("end_turn", text("It is 09:30.")),
    ])
    result = asyncio.run(HelpdeskAssistant(FakeToolbox()).respond([], "What time is it?"))
    assert result.tool_events[0].source == "Local tool"
    assert result.reply == "It is 09:30."


def test_unknown_tool_reports_error(wire):
    wire([
        response("tool_use", tool_use("t1", "delete_everything", {})),
        response("end_turn", text("Sorry.")),
    ])
    result = asyncio.run(HelpdeskAssistant(FakeToolbox()).respond([], "x"))
    assert result.tool_events[0].is_error is True


def test_refusal_keeps_previous_history(wire):
    wire([response("refusal")])
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]
    result = asyncio.run(HelpdeskAssistant(FakeToolbox()).respond(history, "bad request"))
    assert result.reply == REFUSAL_REPLY
    assert result.history == history
