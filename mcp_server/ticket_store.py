"""In-memory ticket storage backed by a plain Python dictionary."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path

TICKET_PREFIX = "IT-"
TICKET_ID_PATTERN = re.compile(r"^IT-(\d{1,9})$")
FIRST_TICKET_NUMBER = 101
ALLOWED_PRIORITIES = ("Low", "Medium", "High")
DEFAULT_PRIORITY = "Medium"
INITIAL_STATUS = "Open"

MAX_EMPLOYEE_LENGTH = 100
MAX_ISSUE_LENGTH = 200
MAX_DESCRIPTION_LENGTH = 2000


class TicketValidationError(ValueError):
    """Raised when ticket input fails validation."""


class TicketNotFoundError(LookupError):
    """Raised when a ticket ID does not exist."""


def _clean_text(value: str, field: str, max_length: int) -> str:
    if not isinstance(value, str):
        raise TicketValidationError(f"{field} must be text.")
    cleaned = " ".join(value.split())
    if not cleaned:
        raise TicketValidationError(f"{field} is required.")
    if len(cleaned) > max_length:
        raise TicketValidationError(f"{field} must be at most {max_length} characters.")
    return cleaned


def normalize_ticket_id(ticket_id: str) -> str:
    """Validate a ticket ID such as 'IT-101' (case-insensitive) and return its canonical form."""
    if not isinstance(ticket_id, str):
        raise TicketValidationError("ticket_id must be text.")
    candidate = ticket_id.strip().upper()
    if not TICKET_ID_PATTERN.match(candidate):
        raise TicketValidationError("ticket_id must look like 'IT-101'.")
    return candidate


def normalize_priority(priority: str | None) -> str:
    if priority is None or not str(priority).strip():
        return DEFAULT_PRIORITY
    for allowed in ALLOWED_PRIORITIES:
        if str(priority).strip().lower() == allowed.lower():
            return allowed
    raise TicketValidationError(f"priority must be one of {', '.join(ALLOWED_PRIORITIES)}.")


class TicketStore:
    """Thread-safe dictionary of tickets keyed by ticket ID."""

    def __init__(self) -> None:
        self._tickets: dict[str, dict[str, str]] = {}
        self._lock = threading.Lock()

    def load_seed(self, path: Path) -> int:
        """Load seed tickets from a JSON list. Returns the number loaded."""
        records = json.loads(path.read_text(encoding="utf-8"))
        with self._lock:
            for record in records:
                ticket_id = normalize_ticket_id(record["ticket_id"])
                self._tickets[ticket_id] = {**record, "ticket_id": ticket_id}
        return len(records)

    def _next_ticket_id(self) -> str:
        numbers = [int(TICKET_ID_PATTERN.match(tid).group(1)) for tid in self._tickets]
        next_number = max(numbers) + 1 if numbers else FIRST_TICKET_NUMBER
        return f"{TICKET_PREFIX}{next_number}"

    def create(self, employee: str, issue: str, description: str, priority: str | None = None) -> dict[str, str]:
        ticket = {
            "employee": _clean_text(employee, "employee", MAX_EMPLOYEE_LENGTH),
            "issue": _clean_text(issue, "issue", MAX_ISSUE_LENGTH),
            "description": _clean_text(description, "description", MAX_DESCRIPTION_LENGTH),
            "priority": normalize_priority(priority),
            "status": INITIAL_STATUS,
        }
        with self._lock:
            ticket_id = self._next_ticket_id()
            self._tickets[ticket_id] = {"ticket_id": ticket_id, **ticket}
            return dict(self._tickets[ticket_id])

    def get(self, ticket_id: str) -> dict[str, str]:
        canonical = normalize_ticket_id(ticket_id)
        with self._lock:
            ticket = self._tickets.get(canonical)
        if ticket is None:
            raise TicketNotFoundError(f"Ticket {canonical} was not found.")
        return dict(ticket)
