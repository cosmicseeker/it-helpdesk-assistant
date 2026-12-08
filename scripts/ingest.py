"""Embed the IT Support FAQ with Voyage AI and store it in ChromaDB.

Run once (and again whenever data/it_sector.txt changes):  python -m scripts.ingest
"""

from __future__ import annotations

from helpdesk.config import FAQ_PATH, settings
from helpdesk.rag.faq_loader import load_faq
from helpdesk.rag.vector_store import FaqVectorStore


def main() -> None:
    chunks = load_faq(FAQ_PATH)
    store = FaqVectorStore.open()
    indexed = store.index(chunks)
    print(f"Indexed {indexed} FAQ sections into '{settings.chroma_collection}' at {settings.chroma_path}")


if __name__ == "__main__":
    main()
