"""Offline tests for tool schemas, tool dispatch, and the explicit agent loop."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from psagent.agent import MAX_STEPS, SYSTEM_PROMPT, run_agent
from psagent.config import Settings
from psagent.ingest import ingest_docs
from psagent.llm import FakeLLM, LLMResponse, ToolCall, _from_gemini_response, build_llm
from psagent.tools import TOOL_SPECS, build_tools, execute_tool
from scripts.make_mock_data import generate_mock_data


@pytest.fixture()
def agent_settings(tmp_path: Path) -> Settings:
    """Create isolated mock docs, ChromaDB index, and SQLite DB for offline tests."""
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
        collection_name="test_agent_docs",
    )
    ingest_docs(settings=settings)
    return settings


def test_tools_have_valid_schemas_and_return_strings(agent_settings: Settings) -> None:
    """Verify tool definitions expose JSON schemas and return readable error strings."""
    names = [spec.name for spec in TOOL_SPECS]
    assert names == ["search_docs", "describe_database", "run_sql"]
    for spec in TOOL_SPECS:
        assert spec.description.strip()
        assert spec.parameters.get("type") == "object"

    registry = build_tools(agent_settings)
    assert "Unknown tool" in execute_tool(registry, "missing_tool", {})
    assert "missing required 'query'" in execute_tool(registry, "search_docs", {})
    assert "missing required 'sql'" in execute_tool(registry, "run_sql", {})


def test_agent_docs_only_question(agent_settings: Settings) -> None:
    """Verify docs-only flow retrieves real chunks and cites [source: filename]."""
    llm = FakeLLM(
        [
            LLMResponse(
                tool_calls=(
                    ToolCall(
                        name="search_docs",
                        arguments={"query": "NSR-API-429 rate limit Retry-After", "k": 4},
                        call_id="c1",
                    ),
                )
            ),
            LLMResponse(
                text=(
                    "For NSR-API-429, respect the Retry-After header and batch up to 500 "
                    "records [source: 02_erp_api_based_exchange_runbook.md]."
                )
            ),
        ]
    )

    result = run_agent("How do I fix NSR-API-429?", llm=llm, settings=agent_settings)

    assert result.stopped_reason == "completed"
    assert result.steps_used == 2
    assert len(result.trace) == 1
    assert result.trace[0].tool_name == "search_docs"
    assert "02_erp_api_based_exchange_runbook.md" in result.trace[0].result_preview
    assert "[source: 02_erp_api_based_exchange_runbook.md]" in result.final_answer
    assert llm.calls[0]["system_prompt"] == SYSTEM_PROMPT
    assert llm.calls[0]["tools"] == ["search_docs", "describe_database", "run_sql"]


def test_agent_sql_only_question(agent_settings: Settings) -> None:
    """Verify SQL-only flow inspects schema first, runs SELECT, and reports SQL."""
    sql = "SELECT COUNT(*) AS enterprise_count FROM customers WHERE tier = 'Enterprise'"
    llm = FakeLLM(
        [
            LLMResponse(
                tool_calls=(ToolCall(name="describe_database", arguments={}, call_id="c1"),)
            ),
            LLMResponse(
                tool_calls=(ToolCall(name="run_sql", arguments={"sql": sql}, call_id="c2"),)
            ),
            LLMResponse(text=f"Enterprise customer count is shown via SQL:\n`{sql}`"),
        ]
    )

    result = run_agent(
        "How many Enterprise customers do we have?",
        llm=llm,
        settings=agent_settings,
    )

    assert result.stopped_reason == "completed"
    assert result.steps_used == 3
    assert [step.tool_name for step in result.trace] == ["describe_database", "run_sql"]
    assert "Table: customers" in result.trace[0].result_preview
    assert "enterprise_count" in result.trace[1].result_preview
    assert sql in result.final_answer


def test_agent_two_tool_question(agent_settings: Settings) -> None:
    """Verify multi-step agent combines SQL database lookup with markdown doc search."""
    sql = (
        "SELECT c.name, i.erp_system FROM customers AS c "
        "INNER JOIN implementations AS i ON c.id = i.customer_id "
        "ORDER BY c.id LIMIT 1"
    )
    llm = FakeLLM(
        [
            LLMResponse(
                tool_calls=(ToolCall(name="describe_database", arguments={}, call_id="c1"),)
            ),
            LLMResponse(
                tool_calls=(ToolCall(name="run_sql", arguments={"sql": sql}, call_id="c2"),)
            ),
            LLMResponse(
                tool_calls=(
                    ToolCall(
                        name="search_docs",
                        arguments={"query": "ERP-2012 NDC-11 remediation", "k": 3},
                        call_id="c3",
                    ),
                )
            ),
            LLMResponse(
                text=(
                    "HelixBio Therapeutics uses Oracle NetSuite (per SQL query) and "
                    "ERP-2012 requires running the Product Master sync "
                    "[source: 03_erp_error_codes_and_fixes.md]."
                )
            ),
        ]
    )

    result = run_agent(
        "Which ERP does HelixBio Therapeutics use and how do we fix ERP-2012?",
        llm=llm,
        settings=agent_settings,
    )

    assert result.stopped_reason == "completed"
    assert result.steps_used == 4
    assert [step.tool_name for step in result.trace] == [
        "describe_database",
        "run_sql",
        "search_docs",
    ]
    assert "HelixBio Therapeutics" in result.trace[1].result_preview
    assert result.trace[2].result_preview
    assert "03_erp_error_codes_and_fixes.md" in result.trace[2].raw_output
    assert "[source: 03_erp_error_codes_and_fixes.md]" in result.final_answer


def test_agent_stops_at_max_steps(agent_settings: Settings) -> None:
    """Verify the agent loop halts cleanly after MAX_STEPS=6 if LLM keeps calling tools."""
    repeated_calls = [
        LLMResponse(
            tool_calls=(ToolCall(name="describe_database", arguments={}, call_id=f"c{i}"),)
        )
        for i in range(MAX_STEPS)
    ]
    llm = FakeLLM(repeated_calls)

    result = run_agent("Loop forever please", llm=llm, settings=agent_settings)

    assert MAX_STEPS == 6
    assert result.stopped_reason == "max_steps"
    assert result.steps_used == MAX_STEPS
    assert len(result.trace) == MAX_STEPS
    assert len(llm.calls) == MAX_STEPS
    assert "6" in result.final_answer


def test_agent_recovers_from_sql_error(agent_settings: Settings) -> None:
    """Verify agent passes SQL errors back to LLM so it can self-correct."""
    llm = FakeLLM(
        [
            LLMResponse(
                tool_calls=(
                    ToolCall(
                        name="run_sql",
                        arguments={"sql": "SELECT bad_col FROM customers"},
                        call_id="c1",
                    ),
                )
            ),
            LLMResponse(
                tool_calls=(
                    ToolCall(
                        name="run_sql",
                        arguments={"sql": "SELECT COUNT(*) AS total FROM customers"},
                        call_id="c2",
                    ),
                )
            ),
            LLMResponse(text="There are 30 customers (`SELECT COUNT(*) AS total FROM customers`)."),
        ]
    )

    result = run_agent("How many customers exist?", llm=llm, settings=agent_settings)

    assert result.stopped_reason == "completed"
    assert len(result.trace) == 2
    assert "bad_col" in result.trace[0].result_preview
    assert "30" in result.final_answer


def test_agent_and_llm_validation_helpers(agent_settings: Settings) -> None:
    """Verify input validation, FakeLLM exhaustion, and response parsing helpers."""
    with pytest.raises(ValueError):
        run_agent("   ", llm=FakeLLM([]), settings=agent_settings)
    with pytest.raises(ValueError):
        run_agent("hi", llm=FakeLLM([]), settings=agent_settings, max_steps=0)
    with pytest.raises(ValueError):
        build_llm(Settings(llm_provider="gemini", gemini_api_key=""))
    with pytest.raises(ValueError):
        build_llm(Settings(llm_provider="unknown"))

    empty_llm = FakeLLM([])
    with pytest.raises(RuntimeError):
        empty_llm.generate(system_prompt="sys", messages=[], tools=[])

    fake_raw = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(
                    parts=[
                        SimpleNamespace(
                            function_call=SimpleNamespace(name="describe_database", args={}),
                            text=None,
                        ),
                        SimpleNamespace(function_call=None, text="Checking schema."),
                    ]
                )
            )
        ]
    )
    parsed = _from_gemini_response(fake_raw)
    assert parsed.text == "Checking schema."
    assert parsed.tool_calls == (
        ToolCall(name="describe_database", arguments={}, call_id="call_0"),
    )
