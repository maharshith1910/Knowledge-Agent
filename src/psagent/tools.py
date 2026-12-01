"""Tool definitions, JSON schemas, and dispatch helpers for the knowledge agent.

Why this exists:
    Isolating tool schemas and argument parsing from the agent loop lets the
    agent (and future MCP server) share one canonical definition of `search_docs`,
    `describe_database`, and `run_sql`, each returning plain text the LLM can read.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from psagent import retriever, sql_tool
from psagent.config import Settings, load_settings
from psagent.llm import ToolSpec

SEARCH_DOCS_SPEC = ToolSpec(
    name="search_docs",
    description=(
        "Search NorthStar Rev Professional Services markdown docs (runbooks, error codes, "
        "onboarding checklists, SLAs, migration guides, and policies) for how-to and policy "
        "answers. Returns ranked chunks with [source: filename] citations."
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": (
                    "Search keywords, natural-language question, or error code "
                    "(for example, 'NSR-API-429 rate limit' or 'Cognos migration')."
                ),
            },
            "k": {
                "type": "integer",
                "description": "Maximum number of chunks to return (default 4).",
                "default": 4,
            },
        },
        "required": ["query"],
    },
)

DESCRIBE_DATABASE_SPEC = ToolSpec(
    name="describe_database",
    description=(
        "Inspect the NorthStar Rev SQLite operational database schema. Returns all table "
        "names, column definitions, and 2 sample rows per table. Call this before writing "
        "any SQL query."
    ),
    parameters={
        "type": "object",
        "properties": {},
        "required": [],
    },
)

RUN_SQL_SPEC = ToolSpec(
    name="run_sql",
    description=(
        "Execute one read-only SQLite SELECT query against the operational database "
        "(customers, implementations, tickets, reports). Enforces max 100 rows and rejects "
        "writes, pragmas, comments, or multiple statements."
    ),
    parameters={
        "type": "object",
        "properties": {
            "sql": {
                "type": "string",
                "description": "A single plain SQLite SELECT query with no comments or chaining.",
            },
        },
        "required": ["sql"],
    },
)

TOOL_SPECS: list[ToolSpec] = [SEARCH_DOCS_SPEC, DESCRIBE_DATABASE_SPEC, RUN_SQL_SPEC]


@dataclass(frozen=True)
class RegisteredTool:
    """Pairs a ToolSpec schema with its concrete execution function."""

    spec: ToolSpec
    handler: Callable[[dict[str, Any]], str]


def search_docs(query: str, k: int = 4, *, settings: Settings | None = None) -> str:
    """Search markdown docs and format retrieved chunks with explicit source citations."""
    if not isinstance(query, str) or not query.strip():
        return "Tool error in search_docs: 'query' must be a non-empty string."
    if not isinstance(k, int) or isinstance(k, bool) or k <= 0:
        return "Tool error in search_docs: 'k' must be a positive integer."

    cfg = settings or load_settings()
    try:
        chunks = retriever.search(query, k=min(k, 10), settings=cfg)
    except Exception as exc:  # noqa: BLE001 - return readable error for LLM recovery.
        return f"Tool error in search_docs: {exc}"

    if not chunks:
        return "No matching documentation chunks found. Try rewording the search query."

    formatted: list[str] = []
    for chunk in chunks:
        formatted.append(
            f"[source: {chunk.source}] (chunk {chunk.chunk_index}, "
            f"similarity={chunk.similarity:.4f})\n{chunk.text}"
        )
    return "\n\n---\n\n".join(formatted)


def describe_database(*, settings: Settings | None = None) -> str:
    """Return SQLite table schemas and 2 sample rows per table as text."""
    cfg = settings or load_settings()
    return sql_tool.describe_schema(settings=cfg)


def run_sql(sql: str, *, settings: Settings | None = None) -> str:
    """Execute one read-only SELECT query and return rows or a readable error."""
    if not isinstance(sql, str):
        return "Tool error in run_sql: 'sql' must be a string."
    cfg = settings or load_settings()
    result = sql_tool.run_select(sql, settings=cfg)
    return result.format_for_llm()


def build_tools(settings: Settings | None = None) -> dict[str, RegisteredTool]:
    """Build the tool registry bound to `settings`."""
    cfg = settings or load_settings()

    def _handle_search_docs(args: dict[str, Any]) -> str:
        query = args.get("query")
        k = args.get("k", 4)
        if query is None:
            return "Invalid arguments for search_docs: missing required 'query'."
        return search_docs(query=query, k=k, settings=cfg)

    def _handle_describe_database(args: dict[str, Any]) -> str:
        del args
        return describe_database(settings=cfg)

    def _handle_run_sql(args: dict[str, Any]) -> str:
        sql = args.get("sql")
        if sql is None:
            return "Invalid arguments for run_sql: missing required 'sql'."
        return run_sql(sql=sql, settings=cfg)

    return {
        SEARCH_DOCS_SPEC.name: RegisteredTool(SEARCH_DOCS_SPEC, _handle_search_docs),
        DESCRIBE_DATABASE_SPEC.name: RegisteredTool(
            DESCRIBE_DATABASE_SPEC, _handle_describe_database
        ),
        RUN_SQL_SPEC.name: RegisteredTool(RUN_SQL_SPEC, _handle_run_sql),
    }


def execute_tool(
    registry: dict[str, RegisteredTool],
    name: str,
    arguments: dict[str, Any],
) -> str:
    """Dispatch a tool call safely and always return a string result."""
    tool = registry.get(name)
    if tool is None:
        available = ", ".join(sorted(registry))
        return f"Unknown tool {name!r}. Available tools: {available}."
    if not isinstance(arguments, dict):
        return f"Invalid arguments for {name}: expected JSON object."
    return tool.handler(arguments)
