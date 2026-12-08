"""Central configuration. Every tunable value is read from the environment (.env)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
FAQ_PATH = DATA_DIR / "it_sector.txt"
SEED_TICKETS_PATH = DATA_DIR / "mcp_tool_data.json"

load_dotenv(PROJECT_ROOT / ".env")


class ConfigError(RuntimeError):
    """Raised when a required setting is missing."""


def _env(name: str, default: str) -> str:
    return os.getenv(name, "").strip() or default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    return int(raw) if raw else default


def require_env(name: str) -> str:
    """Return a required secret from the environment, or fail with a clear message."""
    value = os.getenv(name, "").strip()
    if not value:
        raise ConfigError(f"{name} is not set. Add it to the .env file (see .env.example).")
    return value


@dataclass(frozen=True)
class Settings:
    claude_model: str = _env("CLAUDE_MODEL", "claude-opus-5-5")
    claude_effort: str = _env("CLAUDE_EFFORT", "medium")
    claude_max_tokens: int = _env_int("CLAUDE_MAX_TOKENS", 16000)
    max_tool_rounds: int = _env_int("MAX_TOOL_ROUNDS", 8)
    web_search_max_uses: int = _env_int("WEB_SEARCH_MAX_USES", 3)

    voyage_model: str = _env("VOYAGE_MODEL", "voyage-3.5")
    chroma_path: str = _env("CHROMA_PATH", str(PROJECT_ROOT / "chroma_db"))
    chroma_collection: str = _env("CHROMA_COLLECTION", "it_support_faq")
    rag_top_k: int = _env_int("RAG_TOP_K", 3)

    mcp_host: str = _env("MCP_HOST", "127.0.0.1")
    mcp_port: int = _env_int("MCP_PORT", 8765)

    @property
    def mcp_url(self) -> str:
        return f"http://{self.mcp_host}:{self.mcp_port}/mcp"


settings = Settings()
