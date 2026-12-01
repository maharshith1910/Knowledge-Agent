"""Offline tests validating eval/questions.json alignment and eval/run_eval.py."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from eval.run_eval import load_questions, run_evaluation
from psagent.config import Settings
from psagent.ingest import ingest_docs
from psagent.llm import FakeLLM, LLMResponse, ToolCall
from scripts.make_mock_data import generate_mock_data


def test_questions_json_structure_and_mock_data_alignment() -> None:
    """Verify eval/questions.json has 15 questions aligned with generated docs and DB."""
    repo_root = Path(__file__).resolve().parent.parent
    questions_path = repo_root / "eval" / "questions.json"
    items = json.loads(questions_path.read_text(encoding="utf-8"))

    assert len(items) == 15
    categories = [item["category"] for item in items]
    assert categories.count("docs") == 5
    assert categories.count("sql") == 5
    assert categories.count("both") == 3
    assert categories.count("unanswerable") == 2

    docs_dir = repo_root / "data" / "docs"
    for item in items:
        assert item["question"].strip()
        assert isinstance(item["expected_tools"], list)
        assert isinstance(item["expected_keywords"], list)
        if item["expected_source"] is not None:
            source_file = docs_dir / item["expected_source"]
            assert source_file.exists(), f"Missing doc {source_file}"


def test_questions_json_db_facts_match_seeded_sqlite(tmp_path: Path) -> None:
    """Verify expected DB facts in questions.json match seed=42 SQLite records."""
    docs_dir = tmp_path / "docs"
    db_path = tmp_path / "ps.db"
    generate_mock_data(docs_dir=docs_dir, db_path=db_path, seed=42)

    with sqlite3.connect(db_path) as conn:
        tiers = dict(conn.execute("SELECT tier, COUNT(*) FROM customers GROUP BY tier;").fetchall())
        dupes = conn.execute(
            "SELECT COUNT(*) FROM reports WHERE duplicate_of IS NOT NULL;"
        ).fetchone()[0]
        open_sev1 = {
            row[0]
            for row in conn.execute(
                "SELECT c.name FROM tickets t "
                "JOIN customers c ON t.customer_id = c.id "
                "WHERE t.severity = 'SEV-1' AND t.status = 'Open';"
            ).fetchall()
        }

    assert tiers == {"Enterprise": 12, "Growth": 10, "Strategic": 8}
    assert dupes == 15
    assert open_sev1 == {"Kestrel Life Sciences", "Lumina Biosolutions", "Meridian Surgical"}


def test_run_evaluation_with_limit_and_fake_llm(tmp_path: Path) -> None:
    """Verify run_evaluation supports --limit, computes metrics, and writes results.md."""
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
        collection_name="test_eval_docs",
    )
    ingest_docs(settings=settings)

    questions = [
        {
            "id": "D1",
            "category": "docs",
            "question": "How do we fix error code NSR-FILE-204 in SFTP file exchange?",
            "expected_tools": ["search_docs"],
            "expected_keywords": ["PGP", "Production"],
            "expected_source": "01_erp_file_based_exchange_runbook.md",
        },
        {
            "id": "S3",
            "category": "sql",
            "question": "How many Cognos reports are duplicates?",
            "expected_tools": ["describe_database", "run_sql"],
            "expected_keywords": ["15"],
            "expected_source": None,
        },
        {
            "id": "U1",
            "category": "unanswerable",
            "question": "What is NorthStar Rev stock price?",
            "expected_tools": [],
            "expected_keywords": [],
            "expected_source": None,
        },
    ]
    q_path = tmp_path / "questions.json"
    q_path.write_text(json.dumps(questions), encoding="utf-8")
    out_path = tmp_path / "results.md"

    assert len(load_questions(q_path, limit=2)) == 2

    scripts = iter(
        [
            FakeLLM(
                [
                    LLMResponse(
                        tool_calls=(
                            ToolCall("search_docs", {"query": "NSR-FILE-204 PGP", "k": 4}),
                        )
                    ),
                    LLMResponse(
                        text=(
                            "Update the Production PGP public key "
                            "[source: 01_erp_file_based_exchange_runbook.md]."
                        )
                    ),
                ]
            ),
            FakeLLM(
                [
                    LLMResponse(tool_calls=(ToolCall("describe_database", {}),)),
                    LLMResponse(
                        tool_calls=(
                            ToolCall(
                                "run_sql",
                                {
                                    "sql": (
                                        "SELECT COUNT(*) AS dupes FROM reports "
                                        "WHERE duplicate_of IS NOT NULL"
                                    )
                                },
                            ),
                        )
                    ),
                    LLMResponse(text="There are 15 duplicate Cognos reports."),
                ]
            ),
            FakeLLM([LLMResponse(text="I do not know; stock price is not in our docs or DB.")]),
        ]
    )

    summary = run_evaluation(
        questions_path=q_path,
        output_path=out_path,
        limit=3,
        settings=settings,
        llm_factory=lambda _cfg: next(scripts),
    )

    assert summary.total_questions == 3
    assert summary.tool_routing_accuracy == 1.0
    assert summary.retrieval_hit_rate == 1.0
    assert summary.keyword_match_rate == 1.0
    assert summary.refusal_correctness == 1.0
    assert out_path.exists()
    report_text = out_path.read_text(encoding="utf-8")
    assert "| Tool-routing accuracy | 100.0% |" in report_text
    assert "| D1 | docs |" in report_text
