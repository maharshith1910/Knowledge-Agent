"""Official Python MCP (FastMCP) stdio server for NorthStar Rev knowledge tools.

Why this exists:
    Exposing `search_docs`, `describe_database`, and `run_sql` over the Model
    Context Protocol lets external MCP clients (such as Claude Desktop or the
    MCP Inspector) reuse the exact same retrieval and read-only SQL guardrails
    as the built-in agent.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from psagent import tools
from psagent.config import Settings, load_settings

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent

mcp = FastMCP(
    name="ps-knowledge-agent",
    instructions=(
        "NorthStar Rev Professional Services knowledge server (100% fictional mock data). "
        "Use search_docs for runbooks/policies, call describe_database before run_sql, "
        "and cite [source: filename] or the SQL query used."
    ),
)


def _resolve_repo_path(path: Path) -> Path:
    """Anchor relative paths to repo root when launched from an external MCP client."""
    return path if path.is_absolute() else _REPO_ROOT / path


def _get_settings() -> Settings:
    """Load settings from `.env` / environment and anchor relative data paths."""
    env_file = _REPO_ROOT / ".env"
    cfg = load_settings(env_path=env_file if env_file.exists() else None)
    return replace(
        cfg,
        chroma_dir=_resolve_repo_path(cfg.chroma_dir),
        sqlite_path=_resolve_repo_path(cfg.sqlite_path),
        docs_dir=_resolve_repo_path(cfg.docs_dir),
    )


@mcp.tool(description=tools.SEARCH_DOCS_SPEC.description)
def search_docs(query: str, k: int = 4) -> str:
    """Search NorthStar Rev markdown playbooks and return cited text chunks."""
    return tools.search_docs(query=query, k=k, settings=_get_settings())


@mcp.tool(description=tools.DESCRIBE_DATABASE_SPEC.description)
def describe_database() -> str:
    """Inspect SQLite tables, columns, and 2 sample rows per table."""
    return tools.describe_database(settings=_get_settings())


@mcp.tool(description=tools.RUN_SQL_SPEC.description)
def run_sql(sql: str) -> str:
    """Execute one read-only SQLite SELECT statement (max 100 rows, timeout enforced)."""
    return tools.run_sql(sql=sql, settings=_get_settings())


def main() -> None:
    """Run the MCP server over stdio transport (stdout is reserved for JSON-RPC)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
