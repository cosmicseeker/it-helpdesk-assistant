"""Streamlit chat interface for the AI-Powered IT Helpdesk Assistant.

Run with:  streamlit run app.py   (start the MCP server first: python -m mcp_server.server)
"""

from __future__ import annotations

import asyncio
import json
import logging

import anthropic
import streamlit as st

from helpdesk.assistant import HelpdeskAssistant, ToolEvent
from helpdesk.config import ConfigError, settings
from helpdesk.rag.vector_store import FaqVectorStore
from helpdesk.tools.local_tools import LocalToolbox
from helpdesk.tools.mcp_bridge import McpUnavailableError

logger = logging.getLogger(__name__)

PAGE_TITLE = "IT Helpdesk Assistant"
WELCOME = "Hi! I'm the IT Helpdesk Assistant. Ask me an IT question, or ask me to create or check a support ticket."
SAMPLE_PROMPTS = (
    "How do I fix network connectivity issues?",
    "My computer is running slow. What should I do?",
    "How do I configure my email?",
    "How can I protect my laptop from malware?",
    "Search for the latest Windows 11 Wi-Fi troubleshooting steps.",
    "Find solutions for Outlook not syncing emails.",
    "Create a ticket for my laptop running slowly.",
    "Check the status of ticket IT-101.",
    "What is the current date and time?",
)
GENERIC_ERROR = "Something went wrong while answering. Please try again in a moment."
TICKET_FIELDS = ("ticket_id", "employee", "issue", "description", "priority", "status")


@st.cache_resource
def get_assistant() -> HelpdeskAssistant:
    return HelpdeskAssistant(LocalToolbox(FaqVectorStore.open()))


def friendly_error(exc: Exception) -> str:
    """Map failures to messages that are safe to show employees (no internals)."""
    if isinstance(exc, ConfigError):
        return f"Configuration problem: {exc}"
    if isinstance(exc, McpUnavailableError):
        return "The ticket system (IT Helpdesk MCP Server) is not running. Start it with `python -m mcp_server.server`."
    if isinstance(exc, anthropic.AuthenticationError):
        return "The assistant could not authenticate with Claude. Check ANTHROPIC_API_KEY or run `ant auth login`."
    if isinstance(exc, anthropic.RateLimitError):
        return "The assistant is busy right now. Please try again in a minute."
    if isinstance(exc, anthropic.APIConnectionError):
        return "The assistant could not reach Claude. Check your internet connection."
    return GENERIC_ERROR


def ticket_from_event(event: ToolEvent) -> dict | None:
    if event.source != "MCP server" or event.is_error:
        return None
    try:
        payload = json.loads(event.output)
    except json.JSONDecodeError:
        return None
    ticket = payload.get("ticket") if isinstance(payload, dict) else None
    return {k: ticket.get(k, "") for k in TICKET_FIELDS} if isinstance(ticket, dict) else None


def render_events(events: list[ToolEvent]) -> None:
    for event in events:
        ticket = ticket_from_event(event)
        if ticket:
            st.markdown(f"**Ticket {ticket['ticket_id']}**")
            st.table({"Field": [k.replace("_", " ").title() for k in ticket], "Value": list(ticket.values())})
    if events:
        with st.expander(f"Tools used ({len(events)})"):
            for event in events:
                status = "failed" if event.is_error else "ok"
                st.markdown(f"**{event.name}** · {event.source} · {status}")
                st.caption("Input")
                st.code(json.dumps(event.input, indent=2), language="json")
                st.caption("Output")
                st.code(event.output, language="json")


def init_state() -> None:
    st.session_state.setdefault("history", [])
    st.session_state.setdefault("chat", [])


def render_sidebar() -> str | None:
    with st.sidebar:
        st.header("Try a sample prompt")
        chosen = None
        for prompt in SAMPLE_PROMPTS:
            if st.button(prompt, use_container_width=True):
                chosen = prompt
        st.divider()
        st.caption(f"Model: {settings.claude_model}")
        st.caption(f"MCP server: {settings.mcp_url}")
        if st.button("Clear conversation", use_container_width=True):
            st.session_state.history = []
            st.session_state.chat = []
            st.rerun()
    return chosen


def handle_turn(user_text: str) -> None:
    st.session_state.chat.append({"role": "user", "text": user_text, "events": []})
    with st.chat_message("user"):
        st.markdown(user_text)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                result = asyncio.run(get_assistant().respond(st.session_state.history, user_text))
            except Exception as exc:  # shown to the employee as a safe message; details go to the log
                logger.exception("Chat turn failed")
                message = friendly_error(exc)
                st.error(message)
                st.session_state.chat.append({"role": "assistant", "text": message, "events": []})
                return
        st.markdown(result.reply)
        render_events(result.tool_events)

    st.session_state.history = result.history
    st.session_state.chat.append({"role": "assistant", "text": result.reply, "events": result.tool_events})


def main() -> None:
    st.set_page_config(page_title=PAGE_TITLE, page_icon=":wrench:")
    st.title(PAGE_TITLE)
    st.caption("Answers from the IT FAQ (RAG), web search, and the IT Helpdesk MCP Server.")
    init_state()
    sample = render_sidebar()

    with st.chat_message("assistant"):
        st.markdown(WELCOME)
    for entry in st.session_state.chat:
        with st.chat_message(entry["role"]):
            st.markdown(entry["text"])
            render_events(entry["events"])

    user_text = st.chat_input("Describe your IT problem...") or sample
    if user_text:
        handle_turn(user_text)


if __name__ == "__main__":
    main()
