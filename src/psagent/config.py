"""Configuration loader for ps-knowledge-agent.

Settings are loaded from `.env` into an immutable dataclass so downstream
modules share a single source of truth without mutating runtime config.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings for the NorthStar Rev knowledge agent."""

    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = ""
    embedder: str = "local"
    chroma_dir: Path = Path("chroma_db")
    sqlite_path: Path = Path("data/ps.db")
    docs_dir: Path = Path("data/docs")
    collection_name: str = "ps_docs"
    chunk_size: int = 500
    chunk_overlap: int = 50


def load_settings(env_path: Path | str | None = None) -> Settings:
    """Load settings from a `.env` file into a frozen `Settings` dataclass.

    Loading via a function rather than at module import time makes tests
    deterministic and keeps configuration easy to override in CI.
    """
    # `override=False` preserves explicit environment variables (e.g. in tests or CI).
    load_dotenv(dotenv_path=env_path, override=False)

    return Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "gemini").strip() or "gemini",
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "").strip(),
        embedder=os.getenv("EMBEDDER", "local").strip() or "local",
        chroma_dir=Path(os.getenv("CHROMA_DIR", "chroma_db")),
        sqlite_path=Path(os.getenv("SQLITE_PATH", "data/ps.db")),
        docs_dir=Path(os.getenv("DOCS_DIR", "data/docs")),
        collection_name=os.getenv("CHROMA_COLLECTION", "ps_docs").strip() or "ps_docs",
        chunk_size=int(os.getenv("CHUNK_SIZE", "500")),
        chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "50")),
    )
