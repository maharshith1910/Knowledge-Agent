"""Offline tests for read-only SQLite schema inspection and query guardrails."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from psagent.sql_tool import SqlResult, describe_schema, run_select
from scripts.make_mock_data import create_database


@pytest.fixture()
def seeded_db(tmp_path: Path) -> Path:
    """Create a deterministic NorthStar Rev mock SQLite DB in a temp folder."""
    db_path = tmp_path / "ps.db"
    create_database(db_path, seed=42)
    return db_path


def test_describe_schema_lists_tables_columns_and_two_samples(
    seeded_db: Path,
    tmp_path: Path,
) -> None:
    """Verify describe_schema returns all tables, columns, and 2 sample rows each."""
    schema_text = describe_schema(db_path=seeded_db)

    for table in ("customers", "implementations", "tickets", "reports"):
        assert f"Table: {table} (" in schema_text

    assert "erp_system" in schema_text
    assert "duplicate_of" in schema_text
    assert "1. {" in schema_text
    assert "2. {" in schema_text
    assert "3. {" not in schema_text

    missing_msg = describe_schema(db_path=tmp_path / "missing.db")
    assert "not found" in missing_msg.lower()


def test_run_select_returns_columns_and_rows(seeded_db: Path) -> None:
    """Verify valid single SELECT queries (with optional trailing ;) return rows and cols."""
    result = run_select(
        "SELECT c.id, c.name, i.erp_system "
        "FROM customers AS c "
        "INNER JOIN implementations AS i ON c.id = i.customer_id "
        "WHERE c.name != 'Drop -- Check' "
        "ORDER BY c.id LIMIT 3;",
        db_path=seeded_db,
    )

    assert result.ok
    assert result.error is None
    assert result.columns == ["id", "name", "erp_system"]
    assert len(result.rows) == 3
    assert not result.truncated


def test_run_select_enforces_limit_100(seeded_db: Path) -> None:
    """Verify unbounded SELECT and high-LIMIT SELECT are both capped at 100 rows."""
    unbounded = run_select("SELECT id, category FROM tickets", db_path=seeded_db)
    assert unbounded.ok
    assert len(unbounded.rows) == 100
    assert unbounded.truncated

    over_limit = run_select("SELECT id FROM tickets LIMIT 180", db_path=seeded_db)
    assert over_limit.ok
    assert len(over_limit.rows) == 100
    assert over_limit.truncated

    small = run_select("SELECT id FROM customers", db_path=seeded_db)
    assert small.ok
    assert len(small.rows) == 30
    assert not small.truncated


@pytest.mark.parametrize(
    "malicious_sql",
    [
        "",
        "   ",
        "DROP TABLE customers",
        "INSERT INTO customers (id, name, region, tier) VALUES (99, 'X', 'EMEA', 'Growth')",
        "UPDATE customers SET tier = 'Enterprise' WHERE id = 1",
        "DELETE FROM tickets WHERE id = 1",
        "ALTER TABLE customers ADD COLUMN hacked TEXT",
        "CREATE TABLE evil (x INT)",
        "ATTACH DATABASE ':memory:' AS extra",
        "PRAGMA writable_schema = ON",
        "PRAGMA table_info(customers)",
        "SELECT id FROM customers; DROP TABLE customers",
        "SELECT 1; SELECT 2",
        "SELECT * FROM customers -- inline comment",
        "SELECT * FROM customers /* block comment */",
        "/* stealth */ SELECT * FROM customers",
        "SELECT * FROM customers; -- trailing comment",
        "WITH cte AS (SELECT id FROM customers) SELECT * FROM cte",
        "(SELECT id FROM customers)",
        "SELECT * FROM customers WHERE name = 'unterminated",
        "SELECT * FROM customers WHERE name = 'ok' AND DROP = 1",
    ],
)
def test_run_select_rejects_malicious_or_non_select_queries(
    seeded_db: Path,
    malicious_sql: str,
) -> None:
    """Verify write ops, pragmas, chaining, and comment tricks are rejected cleanly."""
    result = run_select(malicious_sql, db_path=seeded_db)

    assert not result.ok
    assert result.columns == []
    assert result.rows == []
    assert result.error is not None
    assert len(result.error) > 10

    with sqlite3.connect(seeded_db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM customers;").fetchone()[0] == 30
        assert conn.execute("SELECT COUNT(*) FROM tickets;").fetchone()[0] == 200


def test_run_select_returns_readable_sqlite_errors(seeded_db: Path) -> None:
    """Verify SQLite schema/syntax errors become readable hints for LLM self-correction."""
    bad_col = run_select("SELECT nonexistent_col FROM customers", db_path=seeded_db)
    assert not bad_col.ok
    assert bad_col.error is not None
    assert "nonexistent_col" in bad_col.error
    assert "describe_schema" in bad_col.error

    bad_table = run_select("SELECT * FROM missing_table", db_path=seeded_db)
    assert not bad_table.ok
    assert bad_table.error is not None
    assert "missing_table" in bad_table.error


def test_run_select_timeout_aborts_expensive_query(seeded_db: Path) -> None:
    """Verify runaway cross-joins abort via SQLite progress handler within timeout."""
    slow_sql = "SELECT COUNT(*) FROM tickets a, tickets b, tickets c, tickets d"
    result = run_select(slow_sql, db_path=seeded_db, timeout_seconds=0.02)

    assert not result.ok
    assert result.error is not None
    assert "timed out" in result.error.lower()


def test_sql_result_format_for_llm(seeded_db: Path) -> None:
    """Verify SqlResult.format_for_llm handles empty, normal, and truncated results."""
    empty = run_select("SELECT id FROM customers WHERE id = -1", db_path=seeded_db)
    assert empty.ok
    assert "Rows: 0" in empty.format_for_llm()

    truncated = SqlResult(columns=["id"], rows=[(i,) for i in range(100)], truncated=True)
    assert "truncated at 100 rows" in truncated.format_for_llm()
