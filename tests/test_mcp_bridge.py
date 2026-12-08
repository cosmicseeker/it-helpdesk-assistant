import pytest

from helpdesk.tools.mcp_bridge import _reports_failure


@pytest.mark.parametrize(
    "text, expected",
    [
        ('{"ok": false, "error": "ticket_id must look like \'IT-101\'."}', True),
        ('{"ok": true, "ticket": {"ticket_id": "IT-101"}}', False),
        ("plain text result", False),
        ("[1, 2]", False),
    ],
)
def test_reports_failure(text, expected):
    assert _reports_failure(text) is expected
