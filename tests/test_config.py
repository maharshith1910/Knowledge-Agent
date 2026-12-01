"""Smoke tests for configuration loading and package imports."""

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from psagent import agent, config, ingest, llm, mcp_server, retriever, sql_tool, tools


def test_load_settings_from_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify `.env` values load into an immutable Settings dataclass offline."""
    for var in (
        "LLM_PROVIDER",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "EMBEDDER",
        "CHROMA_DIR",
        "SQLITE_PATH",
        "DOCS_DIR",
    ):
        monkeypatch.delenv(var, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "LLM_PROVIDER=gemini\nGEMINI_API_KEY=\nGEMINI_MODEL=gemini-2.5-flash\nEMBEDDER=local\n",
        encoding="utf-8",
    )

    settings = config.load_settings(env_path=env_file)

    assert settings.llm_provider == "gemini"
    assert settings.gemini_api_key == ""
    assert settings.gemini_model == "gemini-2.5-flash"
    assert settings.embedder == "local"
    assert isinstance(settings.chroma_dir, Path)
    assert all((agent, ingest, llm, mcp_server, retriever, sql_tool, tools))

    with pytest.raises(FrozenInstanceError):
        settings.llm_provider = "other"  # type: ignore[misc]
