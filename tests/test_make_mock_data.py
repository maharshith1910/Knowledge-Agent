"""Offline tests verifying mock markdown docs and SQLite seeding."""

import sqlite3
from pathlib import Path

from scripts.make_mock_data import generate_mock_data


def test_generate_mock_data_is_reproducible(tmp_path: Path) -> None:
    """Verify doc counts/word ranges, SQLite row counts, and fixed-seed determinism."""
    docs_a = tmp_path / "a" / "docs"
    db_a = tmp_path / "a" / "ps.db"
    docs_b = tmp_path / "b" / "docs"
    db_b = tmp_path / "b" / "ps.db"

    summary_a = generate_mock_data(docs_a, db_a, seed=42)
    summary_b = generate_mock_data(docs_b, db_b, seed=42)

    assert summary_a == summary_b

    doc_stats = summary_a["docs"]
    assert isinstance(doc_stats, list)
    assert 12 <= len(doc_stats) <= 15
    for filename, words in doc_stats:
        assert 300 <= words <= 600, f"{filename} word count {words} outside 300-600"

    db_counts = summary_a["db"]
    assert db_counts == {
        "customers": 30,
        "implementations": 40,
        "tickets": 200,
        "reports": 60,
        "cognos_duplicates": 15,
    }

    with sqlite3.connect(db_a) as conn:
        dup_rows = conn.execute(
            """
            SELECT c.platform, l.platform
            FROM reports AS c
            INNER JOIN reports AS l ON c.duplicate_of = l.id;
            """
        ).fetchall()
    assert len(dup_rows) == 15
    assert all(c_plat == "Cognos" and l_plat == "Looker" for c_plat, l_plat in dup_rows)
