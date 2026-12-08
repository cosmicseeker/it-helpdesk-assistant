import pytest

from helpdesk.config import SEED_TICKETS_PATH
from mcp_server.server import check_ticket_status, create_support_ticket, store
from mcp_server.ticket_store import TicketNotFoundError, TicketStore, TicketValidationError


@pytest.fixture
def seeded() -> TicketStore:
    s = TicketStore()
    s.load_seed(SEED_TICKETS_PATH)
    return s


def test_seed_tickets_load(seeded):
    assert seeded.get("IT-101")["status"] == "Open"
    assert seeded.get("it-102")["employee"] == "Priya"


def test_create_assigns_next_id_and_open_status(seeded):
    ticket = seeded.create("Rahul", "Laptop running slowly", "Takes 5 minutes to boot", "high")
    assert ticket["ticket_id"] == "IT-104"
    assert ticket["priority"] == "High"
    assert ticket["status"] == "Open"
    assert seeded.get("IT-104") == ticket


def test_create_defaults_priority(seeded):
    assert seeded.create("Arun", "Printer", "Offline", None)["priority"] == "Medium"


@pytest.mark.parametrize(
    "employee, issue, description, priority",
    [
        ("", "Issue", "Desc", "Low"),
        ("Rahul", "   ", "Desc", "Low"),
        ("Rahul", "Issue", "Desc", "Urgent"),
        ("Rahul", "x" * 201, "Desc", "Low"),
    ],
)
def test_create_rejects_invalid_input(seeded, employee, issue, description, priority):
    with pytest.raises(TicketValidationError):
        seeded.create(employee, issue, description, priority)


def test_get_rejects_bad_and_missing_ids(seeded):
    with pytest.raises(TicketValidationError):
        seeded.get("101; DROP TABLE")
    with pytest.raises(TicketNotFoundError):
        seeded.get("IT-999")


def test_first_id_when_empty():
    assert TicketStore().create("A", "B", "C")["ticket_id"] == "IT-101"


def test_mcp_tools_return_structured_results():
    store.load_seed(SEED_TICKETS_PATH)
    assert check_ticket_status("IT-101") == {"ok": True, "ticket": store.get("IT-101")}
    assert check_ticket_status("IT-999")["ok"] is False
    created = create_support_ticket("Priya", "VPN", "Cannot connect", "Low")
    assert created["ok"] is True
    assert check_ticket_status(created["ticket"]["ticket_id"])["ticket"]["issue"] == "VPN"
    assert create_support_ticket("Priya", "VPN", "Cannot connect", "Critical")["ok"] is False
