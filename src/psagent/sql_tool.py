"""Read-only SQLite inspection and query tool for NorthStar Rev structured data.

Why this exists:
    The agent needs to answer questions about customers, implementations,
    tickets, and BI reports stored in `data/ps.db`. Because an LLM generates the
    SQL at runtime, this module enforces strict read-only guardrails (URI
    read-only mode, single-SELECT validation, SQLite authorizer checks, row
    limits, and execution timeouts) and returns readable error strings so the
    agent can self-correct invalid queries.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from psagent.config import Settings, load_settings

DEFAULT_MAX_ROWS = 100
DEFAULT_TIMEOUT_SECONDS = 5.0

FORBIDDEN_KEYWORDS: frozenset[str] = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "ALTER",
        "CREATE",
        "REPLACE",
        "ATTACH",
        "DETACH",
        "PRAGMA",
        "VACUUM",
        "REINDEX",
        "ANALYZE",
        "BEGIN",
        "COMMIT",
        "ROLLBACK",
        "SAVEPOINT",
        "RELEASE",
        "EXPLAIN",
    }
)

ALLOWED_AUTHORIZER_ACTIONS: frozenset[int] = frozenset(
    {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
    }
)


@dataclass(frozen=True)
class SqlResult:
    """Structured outcome returned by `run_select` for tools and tests."""

    columns: list[str]
    rows: list[tuple[Any, ...]]
    error: str | None = None
    truncated: bool = False

    @property
    def ok(self) -> bool:
        """Return True when the query succeeded without errors."""
        return self.error is None

    def format_for_llm(self) -> str:
        """Render the query result or error message as compact readable text."""
        if self.error is not None:
            return self.error
        if not self.rows:
            return f"Columns: {', '.join(self.columns)}\nRows: 0"
        lines = [" | ".join(self.columns)]
        for row in self.rows:
            lines.append(" | ".join("NULL" if v is None else str(v) for v in row))
        if self.truncated:
            lines.append(f"... (truncated at {len(self.rows)} rows)")
        return "\n".join(lines)


def _connect_readonly(
    db_path: Path,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> sqlite3.Connection:
    """Open SQLite in OS-level read-only URI mode."""
    uri = f"{db_path.resolve().as_uri()}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=timeout_seconds)


def _quote_ident(name: str) -> str:
    """Safely double-quote an internal SQLite table identifier."""
    escaped = name.replace('"', '""')
    return f'"{escaped}"'


def _scan_and_mask_sql(sql: str) -> tuple[str, list[int]]:
    """Reject SQL comments and mask quoted literals/identifiers.

    Why mask quotes:
        Masking string literals (`'...'`) and quoted identifiers (`"..."`)
        prevents false positives on text like `WHERE category = 'Drop Check'`
        while catching comments, semicolons, and forbidden keywords outside them.
    """
    masked_chars: list[str] = []
    semicolon_positions: list[int] = []
    i = 0
    n = len(sql)

    while i < n:
        ch = sql[i]

        # Single- or double-quoted strings/identifiers (SQLite escapes quote by doubling it).
        if ch in ("'", '"', "`"):
            quote = ch
            masked_chars.append(" ")
            i += 1
            closed = False
            while i < n:
                if sql[i] == quote:
                    if i + 1 < n and sql[i + 1] == quote:
                        masked_chars.extend([" ", " "])
                        i += 2
                        continue
                    masked_chars.append(" ")
                    i += 1
                    closed = True
                    break
                masked_chars.append(" ")
                i += 1
            if not closed:
                raise ValueError(f"Unterminated {quote}...{quote} literal in SQL query.")
            continue

        # Bracket-quoted identifiers `[column]`.
        if ch == "[":
            masked_chars.append(" ")
            i += 1
            closed = False
            while i < n:
                masked_chars.append(" ")
                if sql[i] == "]":
                    i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                raise ValueError("Unterminated [...] identifier in SQL query.")
            continue

        # Reject line comments (`--`) and block comments (`/* ... */`) outside quotes.
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            raise ValueError(
                "SQL comments ('--') are not allowed. Submit one plain SELECT statement."
            )
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            raise ValueError(
                "Block comments ('/* ... */') are not allowed. Submit one plain SELECT statement."
            )
        if ch == "*" and i + 1 < n and sql[i + 1] == "/":
            raise ValueError("Unexpected comment terminator ('*/') in SQL query.")

        if ch == ";":
            semicolon_positions.append(i)

        masked_chars.append(ch)
        i += 1

    return "".join(masked_chars), semicolon_positions


def validate_select_sql(sql: str) -> str:
    """Validate that `sql` is a single comment-free SELECT statement."""
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("SQL query is empty. Provide a single SELECT statement.")

    masked_sql, semicolons = _scan_and_mask_sql(sql)

    cleaned_sql = sql.strip()
    cleaned_masked = masked_sql.strip()

    if semicolons:
        # Allow at most one trailing semicolon at the very end of the query.
        if len(semicolons) > 1 or sql[semicolons[0] + 1 :].strip():
            raise ValueError(
                "Multiple statements or embedded semicolons are not allowed. "
                "Submit exactly one SELECT statement."
            )
        cleaned_sql = cleaned_sql[:-1].strip()
        cleaned_masked = cleaned_masked[:-1].strip()

    if not cleaned_sql:
        raise ValueError("SQL query is empty. Provide a single SELECT statement.")

    first_token_match = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\b", cleaned_masked)
    if not first_token_match:
        raise ValueError(
            "Query must start directly with SELECT (parentheses or leading symbols are rejected)."
        )

    first_keyword = first_token_match.group(1).upper()
    if first_keyword != "SELECT":
        raise ValueError(
            f"Only statements starting with SELECT are allowed (got {first_keyword!r})."
        )

    # Scan masked SQL for any forbidden DDL/DML/PRAGMA/ATTACH keyword anywhere in the query.
    for word in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\b", cleaned_masked):
        upper_word = word.upper()
        if upper_word in FORBIDDEN_KEYWORDS:
            raise ValueError(
                f"Forbidden SQL keyword {upper_word!r} is not allowed in read-only mode."
            )

    return cleaned_sql


def _read_only_authorizer(
    action: int,
    arg1: str | None,
    arg2: str | None,
    db_name: str | None,
    trigger: str | None,
) -> int:
    """SQLite C-level authorizer permitting only SELECT, column reads, and safe functions."""
    del arg2, db_name, trigger
    if action not in ALLOWED_AUTHORIZER_ACTIONS:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION and arg1 and arg1.lower() == "load_extension":
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def describe_schema(
    *,
    db_path: Path | None = None,
    settings: Settings | None = None,
) -> str:
    """Return all user tables, column definitions, and 2 sample rows each as text."""
    cfg = settings or load_settings()
    resolved_db = db_path or cfg.sqlite_path
    if not resolved_db.exists():
        return (
            f"SQLite database not found at {resolved_db}. "
            "Run `python scripts/make_mock_data.py` first."
        )

    sections: list[str] = []
    with _connect_readonly(resolved_db) as conn:
        tables = [
            row[0]
            for row in conn.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
                ORDER BY name;
                """
            ).fetchall()
        ]

        for table in tables:
            quoted = _quote_ident(table)
            row_count = conn.execute(f"SELECT COUNT(*) FROM {quoted};").fetchone()[0]
            pragma_rows = conn.execute(f"PRAGMA table_info({quoted});").fetchall()
            col_names = [col[1] for col in pragma_rows]

            col_descriptions: list[str] = []
            for _, name, col_type, notnull, _, pk in pragma_rows:
                flags: list[str] = [col_type or "ANY"]
                if pk:
                    flags.append("PK")
                if notnull and not pk:
                    flags.append("NOT NULL")
                col_descriptions.append(f"{name} ({', '.join(flags)})")

            sample_rows = conn.execute(f"SELECT * FROM {quoted} LIMIT 2;").fetchall()
            lines = [
                f"Table: {table} ({row_count} rows)",
                f"Columns: {', '.join(col_descriptions)}",
                "Sample rows:",
            ]
            if not sample_rows:
                lines.append("  (none)")
            else:
                for idx, row in enumerate(sample_rows, start=1):
                    row_dict = dict(zip(col_names, row, strict=True))
                    lines.append(f"  {idx}. {json.dumps(row_dict)}")
            sections.append("\n".join(lines))

    return "\n\n".join(sections)


def run_select(
    sql: str,
    *,
    db_path: Path | None = None,
    max_rows: int = DEFAULT_MAX_ROWS,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    settings: Settings | None = None,
) -> SqlResult:
    """Execute one validated SELECT query in read-only mode with LIMIT and timeout."""
    if max_rows <= 0:
        return SqlResult(columns=[], rows=[], error="max_rows must be a positive integer.")
    if timeout_seconds <= 0:
        return SqlResult(columns=[], rows=[], error="timeout_seconds must be positive.")

    try:
        cleaned_sql = validate_select_sql(sql)
    except ValueError as exc:
        return SqlResult(columns=[], rows=[], error=f"Rejected SQL query: {exc}")

    cfg = settings or load_settings()
    resolved_db = db_path or cfg.sqlite_path
    if not resolved_db.exists():
        return SqlResult(
            columns=[],
            rows=[],
            error=(
                f"SQLite database not found at {resolved_db}. "
                "Run `python scripts/make_mock_data.py` first."
            ),
        )

    # Fetch one extra row beyond max_rows so we know accurately when truncation occurred.
    bounded_sql = f"SELECT * FROM ({cleaned_sql}) AS _ps_subquery LIMIT {max_rows + 1}"
    deadline = time.monotonic() + timeout_seconds

    def _abort_if_timed_out() -> int:
        return 1 if time.monotonic() > deadline else 0

    try:
        with _connect_readonly(resolved_db, timeout_seconds=timeout_seconds) as conn:
            conn.set_authorizer(_read_only_authorizer)
            conn.set_progress_handler(_abort_if_timed_out, 10_000)
            try:
                cursor = conn.execute(bounded_sql)
                columns = [desc[0] for desc in (cursor.description or ())]
                fetched = cursor.fetchall()
            finally:
                # Clear handlers before closing so connection teardown is never interrupted.
                conn.set_progress_handler(None, 0)
                conn.set_authorizer(None)
    except sqlite3.OperationalError as exc:
        msg = str(exc).lower()
        if "interrupted" in msg:
            return SqlResult(
                columns=[],
                rows=[],
                error=(
                    f"SQL query timed out after {timeout_seconds:.1f}s. "
                    "Add a narrower WHERE filter or avoid cross joins."
                ),
            )
        return SqlResult(
            columns=[],
            rows=[],
            error=f"SQLite error: {exc}. Call describe_schema() to verify tables and columns.",
        )
    except sqlite3.Error as exc:
        return SqlResult(
            columns=[],
            rows=[],
            error=f"SQLite error: {exc}. Call describe_schema() to verify tables and columns.",
        )

    truncated = len(fetched) > max_rows
    rows = fetched[:max_rows]
    return SqlResult(columns=columns, rows=rows, error=None, truncated=truncated)


def main() -> None:
    """CLI entry point: inspect schema or execute a read-only SELECT query."""
    cfg = load_settings()
    parser = argparse.ArgumentParser(description="Read-only SQLite query tool.")
    parser.add_argument("sql", nargs="?", help="Single SELECT statement to execute.")
    parser.add_argument("--schema", action="store_true", help="Print DB schema and sample rows.")
    parser.add_argument("--db-path", type=Path, default=cfg.sqlite_path)
    args = parser.parse_args()

    if args.schema or not args.sql:
        print(describe_schema(db_path=args.db_path, settings=cfg))
        return

    result = run_select(args.sql, db_path=args.db_path, settings=cfg)
    print(result.format_for_llm())


if __name__ == "__main__":
    main()
