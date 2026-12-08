"""Client-side tools executed in this process: FAQ search (RAG) and current date/time."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from helpdesk.rag.vector_store import FaqVectorStore

KNOWLEDGE_BASE_TOOL = "search_it_knowledge_base"
DATETIME_TOOL = "get_current_datetime"
MAX_QUERY_LENGTH = 500

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": KNOWLEDGE_BASE_TOOL,
        "description": (
            "Search the company's IT Support FAQ (vector database) for troubleshooting guidance. "
            "Use this first for common IT questions: network connectivity, software installation, slow "
            "computers, backups, email setup, malware protection, printers/hardware, VPN and mobile devices."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "The employee's question or problem."}},
            "required": ["query"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": DATETIME_TOOL,
        "description": "Return the current local date, time and time zone.",
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
        "strict": True,
    },
]


class ToolInputError(ValueError):
    """Raised when a tool receives invalid input."""


class LocalToolbox:
    def __init__(self, vector_store: FaqVectorStore, clock: Callable[[], datetime] | None = None) -> None:
        self._vector_store = vector_store
        self._clock = clock or (lambda: datetime.now().astimezone())
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
            KNOWLEDGE_BASE_TOOL: self._search_knowledge_base,
            DATETIME_TOOL: self._current_datetime,
        }

    @property
    def definitions(self) -> list[dict[str, Any]]:
        return TOOL_DEFINITIONS

    def handles(self, name: str) -> bool:
        return name in self._handlers

    def run(self, name: str, tool_input: dict[str, Any]) -> str:
        """Run a tool and return its JSON result. Raises ToolInputError for bad input."""
        return json.dumps(self._handlers[name](tool_input))

    def _search_knowledge_base(self, tool_input: dict[str, Any]) -> dict[str, Any]:
        query = tool_input.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ToolInputError("query must be a non-empty string.")
        if len(query) > MAX_QUERY_LENGTH:
            raise ToolInputError(f"query must be at most {MAX_QUERY_LENGTH} characters.")
        matches = self._vector_store.search(query.strip())
        if not matches:
            return {"results": [], "note": "No FAQ entries found. The FAQ may not be indexed yet."}
        return {"results": [{"title": m.title, "content": m.text, "similarity": m.score} for m in matches]}

    def _current_datetime(self, _tool_input: dict[str, Any]) -> dict[str, Any]:
        now = self._clock()
        return {
            "iso": now.isoformat(timespec="seconds"),
            "date": now.strftime("%A, %d %B %Y"),
            "time": now.strftime("%H:%M:%S"),
            "timezone": now.tzname() or "local",
        }
