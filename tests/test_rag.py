import uuid
from datetime import datetime, timezone

import chromadb
import pytest

from helpdesk.config import FAQ_PATH
from helpdesk.rag.faq_loader import load_faq, parse_faq
from helpdesk.rag.vector_store import FaqVectorStore
from helpdesk.tools.local_tools import DATETIME_TOOL, KNOWLEDGE_BASE_TOOL, LocalToolbox, ToolInputError

KEYWORDS = ("network", "slow", "backup", "email", "malware", "printer", "vpn", "smartphone")


def keyword_embedder(texts, _input_type):
    """Deterministic stand-in for Voyage: one dimension per keyword."""
    return [[1.0 if k in t.lower() else 0.0 for k in KEYWORDS] + [0.01] for t in texts]


@pytest.fixture
def vector_store() -> FaqVectorStore:
    collection = chromadb.EphemeralClient().get_or_create_collection(
        name=f"test-{uuid.uuid4().hex}", metadata={"hnsw:space": "cosine"}, embedding_function=None
    )
    store = FaqVectorStore(keyword_embedder, collection)
    store.index(load_faq(FAQ_PATH))
    return store


def test_parse_faq_splits_sections():
    chunks = load_faq(FAQ_PATH)
    assert len(chunks) == 9
    assert chunks[0].title == "Troubleshooting Network Connectivity Issues"
    assert chunks[0].chunk_id == "troubleshooting-network-connectivity-issues"
    assert "Restart your router" in chunks[0].text


def test_parse_faq_ignores_preamble_and_empty_sections():
    chunks = parse_faq("preamble\n## Empty\n\n## Real\nQ: a\nA: b\n")
    assert [c.title for c in chunks] == ["Real"]


def test_search_returns_most_relevant_section(vector_store):
    results = vector_store.search("my email is not working", top_k=1)
    assert results[0].title == "Email Configuration and Troubleshooting"


def test_reindex_is_idempotent(vector_store):
    vector_store.index(load_faq(FAQ_PATH))
    assert vector_store.count() == 9


def test_knowledge_base_tool(vector_store):
    toolbox = LocalToolbox(vector_store)
    output = toolbox.run(KNOWLEDGE_BASE_TOOL, {"query": "How do I protect against malware?"})
    assert "Security and Virus Protection" in output
    with pytest.raises(ToolInputError):
        toolbox.run(KNOWLEDGE_BASE_TOOL, {"query": "  "})


def test_datetime_tool(vector_store):
    fixed = datetime(2026, 12, 8, 9, 30, tzinfo=timezone.utc)
    output = LocalToolbox(vector_store, clock=lambda: fixed).run(DATETIME_TOOL, {})
    assert "2026-12-08T09:30:00+00:00" in output
    assert "Tuesday, 08 December 2026" in output
