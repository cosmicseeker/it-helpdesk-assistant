"""Split the IT Support FAQ document into one chunk per '## ' section."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

SECTION_MARKER = "## "


@dataclass(frozen=True)
class FaqChunk:
    chunk_id: str
    title: str
    text: str


def _slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def parse_faq(raw_text: str) -> list[FaqChunk]:
    """Return one chunk per section. Text before the first section header is ignored."""
    chunks: list[FaqChunk] = []
    title: str | None = None
    body: list[str] = []

    def flush() -> None:
        content = "\n".join(body).strip()
        if title and content:
            chunks.append(FaqChunk(chunk_id=_slugify(title), title=title, text=f"{title}\n{content}"))

    for line in raw_text.splitlines():
        if line.startswith(SECTION_MARKER):
            flush()
            title = line[len(SECTION_MARKER):].strip()
            body = []
        else:
            body.append(line)
    flush()
    return chunks


def load_faq(path: Path) -> list[FaqChunk]:
    return parse_faq(path.read_text(encoding="utf-8"))
