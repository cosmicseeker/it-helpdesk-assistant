"""IT Helpdesk MCP Server.

Exposes create_support_ticket and check_ticket_status over MCP (streamable HTTP).
Tickets live in an in-memory dictionary for the lifetime of this process.

Run with:  python -m mcp_server.server
"""

from __future__ import annotations

import logging

from mcp.server.fastmcp import FastMCP

from helpdesk.config import SEED_TICKETS_PATH, settings
from mcp_server.ticket_store import (
    ALLOWED_PRIORITIES,
    TicketNotFoundError,
    TicketStore,
    TicketValidationError,
)

SERVER_NAME = "IT Helpdesk MCP Server"

logger = logging.getLogger(__name__)

store = TicketStore()
mcp = FastMCP(SERVER_NAME, host=settings.mcp_host, port=settings.mcp_port)


@mcp.tool()
def create_support_ticket(employee: str, issue: str, description: str, priority: str = "Medium") -> dict:
    """Create a new IT support ticket and return it, including its new ticket ID.

    Args:
        employee: Name of the employee reporting the problem.
        issue: Short title of the problem, e.g. "Laptop running slowly".
        description: Details of the problem in the employee's words.
        priority: One of Low, Medium or High. Defaults to Medium.
    """
    try:
        ticket = store.create(employee, issue, description, priority)
    except TicketValidationError as exc:
        return {"ok": False, "error": str(exc), "allowed_priorities": list(ALLOWED_PRIORITIES)}
    logger.info("Created ticket %s", ticket["ticket_id"])
    return {"ok": True, "ticket": ticket}


@mcp.tool()
def check_ticket_status(ticket_id: str) -> dict:
    """Look up an existing IT support ticket by its ID (for example IT-101) and return its details and status.

    Args:
        ticket_id: The ticket ID, in the form IT-<number>.
    """
    try:
        ticket = store.get(ticket_id)
    except (TicketValidationError, TicketNotFoundError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "ticket": ticket}


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    loaded = store.load_seed(SEED_TICKETS_PATH)
    logger.info("%s: loaded %d seed tickets, listening on %s", SERVER_NAME, loaded, settings.mcp_url)
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
