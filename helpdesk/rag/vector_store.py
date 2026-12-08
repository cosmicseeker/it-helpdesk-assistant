"""Vector database for the FAQ: Voyage AI embeddings stored in a persistent ChromaDB collection."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import chromadb
import voyageai

from helpdesk.config import require_env, settings
from helpdesk.rag.faq_loader import FaqChunk

DOCUMENT_INPUT = "document"
QUERY_INPUT = "query"
DISTANCE_METRIC = "cosine"

# (texts, input_type) -> one embedding per text
Embedder = Callable[[Sequence[str], str], list[list[float]]]


@dataclass(frozen=True)
class RetrievedChunk:
    title: str
    text: str
    score: float


def voyage_embedder() -> Embedder:
    client = voyageai.Client(api_key=require_env("VOYAGE_API_KEY"))

    def embed(texts: Sequence[str], input_type: str) -> list[list[float]]:
        return client.embed(list(texts), model=settings.voyage_model, input_type=input_type).embeddings

    return embed


class FaqVectorStore:
    def __init__(self, embedder: Embedder, collection: chromadb.Collection) -> None:
        self._embed = embedder
        self._collection = collection

    @classmethod
    def open(cls, embedder: Embedder | None = None) -> "FaqVectorStore":
        client = chromadb.PersistentClient(path=settings.chroma_path)
        collection = client.get_or_create_collection(
            name=settings.chroma_collection,
            metadata={"hnsw:space": DISTANCE_METRIC},
            embedding_function=None,
        )
        return cls(embedder or voyage_embedder(), collection)

    def count(self) -> int:
        return self._collection.count()

    def index(self, chunks: Sequence[FaqChunk]) -> int:
        """Embed and upsert chunks. Re-running is safe: chunk IDs are stable."""
        if not chunks:
            return 0
        embeddings = self._embed([c.text for c in chunks], DOCUMENT_INPUT)
        self._collection.upsert(
            ids=[c.chunk_id for c in chunks],
            embeddings=embeddings,
            documents=[c.text for c in chunks],
            metadatas=[{"title": c.title} for c in chunks],
        )
        return len(chunks)

    def search(self, query: str, top_k: int = settings.rag_top_k) -> list[RetrievedChunk]:
        available = self.count()
        if available == 0:
            return []
        query_embedding = self._embed([query], QUERY_INPUT)[0]
        result = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, available),
        )
        return [
            RetrievedChunk(title=meta["title"], text=doc, score=round(1 - distance, 4))
            for doc, meta, distance in zip(
                result["documents"][0], result["metadatas"][0], result["distances"][0]
            )
        ]
