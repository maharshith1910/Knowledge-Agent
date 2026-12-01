"""Offline tests calling FastMCP server tool functions directly."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from psagent import mcp_server
from psagent.config import Settings
from psagent.ingest import ingest_docs
from scripts.make_mock_data import generate_mock_data


def test_mcp_tool_functions_direct(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify MCP tools run directly with FakeEmbedder and enforce SQL guardrails."""
    docs_dir = tmp_path / "docs"
    db_path = tmp_path / "ps.db"
    chroma_dir = tmp_path / "chroma_db"
    generate_mock_data(docs_dir=docs_dir, db_path=db_path, seed=42)

    settings = Settings(
        llm_provider="fake",
        embedder="fake",
        docs_dir=docs_dir,
        sqlite_path=db_path,
        chroma_dir=chroma_dir,
        collection_name="test_mcp_docs",
    )
    ingest_docs(settings=settings)

    monkeypatch.setenv("EMBEDDER", "fake")
    monkeypatch.setenv("DOCS_DIR", str(docs_dir))
    monkeypatch.setenv("SQLITE_PATH", str(db_path))
    monkeypatch.setenv("CHROMA_DIR", str(chroma_dir))
    monkeypatch.setenv("CHROMA_COLLECTION", "test_mcp_docs")

    registered = asyncio.run(mcp_server.mcp.list_tools())
    assert [tool.name for tool in registered] == [
        "search_docs",
        "describe_database",
        "run_sql",
    ]

    schema_out = mcp_server.describe_database()
    assert "Table: customers (30 rows)" in schema_out

    sql_ok = mcp_server.run_sql("SELECT COUNT(*) AS cnt FROM customers")
    assert "cnt" in sql_ok
    assert "30" in sql_ok

    sql_blocked = mcp_server.run_sql("DROP TABLE customers")
    assert "Rejected SQL query" in sql_blocked

    docs_out = mcp_server.search_docs("NSR-API-429 rate limit", k=2)
    assert "02_erp_api_based_exchange_runbook.md" in docs_out
