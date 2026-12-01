"""Evaluation runner for the NorthStar Rev knowledge agent.

Why this exists:
    Measures end-to-end tool routing, document retrieval hit rate, answer
    keyword coverage, refusal discipline on unsupported questions, and step
    efficiency against a curated ground-truth set (`eval/questions.json`).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Ensure `python eval/run_eval.py` works even without PYTHONPATH=src.
_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC_DIR = _REPO_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from psagent.agent import AgentResult, run_agent  # noqa: E402
from psagent.config import Settings, load_settings  # noqa: E402
from psagent.llm import LLMProvider, build_llm  # noqa: E402

REFUSAL_PHRASES: tuple[str, ...] = (
    "don't know",
    "do not know",
    "cannot find",
    "can't find",
    "no information",
    "not available",
    "not in the",
    "not covered",
    "not mentioned",
    "unable to find",
    "unable to answer",
    "unsupported",
    "cannot answer",
)


@dataclass(frozen=True)
class QuestionResult:
    """Evaluation outcome for a single benchmark question."""

    qid: str
    category: str
    question: str
    tools_used: list[str]
    steps_used: int
    routing_ok: bool | None
    retrieval_hit: bool | None
    keyword_ok: bool | None
    refusal_ok: bool | None
    answer_preview: str


@dataclass(frozen=True)
class EvalSummary:
    """Aggregated evaluation metrics across all tested questions."""

    total_questions: int
    tool_routing_accuracy: float | None
    retrieval_hit_rate: float | None
    keyword_match_rate: float | None
    refusal_correctness: float | None
    average_steps: float
    rows: list[QuestionResult]


def load_questions(questions_path: Path, limit: int | None = None) -> list[dict[str, Any]]:
    """Load evaluation questions from JSON, optionally slicing to `limit`."""
    data = json.loads(questions_path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"Expected a JSON list in {questions_path}")
    if limit is not None:
        if limit <= 0:
            raise ValueError("--limit must be a positive integer")
        return data[:limit]
    return data


def _score_routing(category: str, expected_tools: list[str], used_tools: list[str]) -> bool | None:
    if not expected_tools:
        return None
    used_set = set(used_tools)
    if not set(expected_tools).issubset(used_set):
        return False
    # Docs-only questions should not invoke SQL; SQL-only should not invoke docs.
    if category == "docs" and "run_sql" in used_set:
        return False
    if category == "sql" and "search_docs" in used_set:
        return False
    return True


def _score_retrieval_hit(expected_source: str | None, result: AgentResult) -> bool | None:
    if not expected_source:
        return None
    for step in result.trace:
        if step.tool_name != "search_docs":
            continue
        text = step.raw_output or step.result_preview
        if expected_source in text:
            return True
    return False


def _score_keywords(expected_keywords: list[str], final_answer: str) -> bool | None:
    if not expected_keywords:
        return None
    lowered = final_answer.lower()
    return all(keyword.lower() in lowered for keyword in expected_keywords)


def _score_refusal(category: str, final_answer: str) -> bool | None:
    if category != "unanswerable":
        return None
    lowered = final_answer.lower()
    return any(phrase in lowered for phrase in REFUSAL_PHRASES)


def _rate(values: list[bool | None]) -> float | None:
    scored = [v for v in values if v is not None]
    if not scored:
        return None
    return sum(1 for v in scored if v) / len(scored)


def evaluate_question(
    item: dict[str, Any],
    *,
    llm: LLMProvider,
    settings: Settings,
) -> QuestionResult:
    """Run the agent on one eval item and compute per-question scores."""
    qid = str(item.get("id", ""))
    category = str(item.get("category", ""))
    question = str(item["question"])
    expected_tools = [str(t) for t in item.get("expected_tools", [])]
    expected_keywords = [str(k) for k in item.get("expected_keywords", [])]
    expected_source = item.get("expected_source")

    agent_result = run_agent(question, llm=llm, settings=settings)
    used_tools = [step.tool_name for step in agent_result.trace]

    preview = " ".join(agent_result.final_answer.split())
    if len(preview) > 90:
        preview = preview[:87] + "..."

    return QuestionResult(
        qid=qid,
        category=category,
        question=question,
        tools_used=used_tools,
        steps_used=agent_result.steps_used,
        routing_ok=_score_routing(category, expected_tools, used_tools),
        retrieval_hit=_score_retrieval_hit(expected_source, agent_result),
        keyword_ok=_score_keywords(expected_keywords, agent_result.final_answer),
        refusal_ok=_score_refusal(category, agent_result.final_answer),
        answer_preview=preview,
    )


def run_evaluation(
    *,
    questions_path: Path,
    output_path: Path,
    limit: int | None = None,
    settings: Settings | None = None,
    llm_factory: Callable[[Settings], LLMProvider] | None = None,
) -> EvalSummary:
    """Execute the eval suite, print a Markdown report, and write `results.md`."""
    cfg = settings or load_settings()
    items = load_questions(questions_path, limit=limit)
    make_llm = llm_factory or build_llm

    rows: list[QuestionResult] = []
    for item in items:
        llm = make_llm(cfg)
        rows.append(evaluate_question(item, llm=llm, settings=cfg))

    avg_steps = sum(r.steps_used for r in rows) / len(rows) if rows else 0.0
    summary = EvalSummary(
        total_questions=len(rows),
        tool_routing_accuracy=_rate([r.routing_ok for r in rows]),
        retrieval_hit_rate=_rate([r.retrieval_hit for r in rows]),
        keyword_match_rate=_rate([r.keyword_ok for r in rows]),
        refusal_correctness=_rate([r.refusal_ok for r in rows]),
        average_steps=avg_steps,
        rows=rows,
    )

    report = format_report(summary)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report, encoding="utf-8")
    return summary


def _fmt_flag(flag: bool | None) -> str:
    if flag is None:
        return "-"
    return "PASS" if flag else "FAIL"


def _fmt_pct(value: float | None) -> str:
    return "N/A" if value is None else f"{value:.1%}"


def format_report(summary: EvalSummary) -> str:
    """Render evaluation metrics and per-question outcomes as Markdown."""
    lines = [
        "# Evaluation Results (`ps-knowledge-agent`)",
        "",
        "## Summary Metrics",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Questions evaluated | {summary.total_questions} |",
        f"| Tool-routing accuracy | {_fmt_pct(summary.tool_routing_accuracy)} |",
        f"| Retrieval hit rate | {_fmt_pct(summary.retrieval_hit_rate)} |",
        f"| Keyword match rate | {_fmt_pct(summary.keyword_match_rate)} |",
        f"| Refusal correctness | {_fmt_pct(summary.refusal_correctness)} |",
        f"| Average steps | {summary.average_steps:.2f} |",
        "",
        "## Per-Question Breakdown",
        "",
        "| ID | Category | Steps | Tools Used | Routing | Retrieval | Keywords | Refusal |",
        "| --- | --- | ---: | --- | --- | --- | --- | --- |",
    ]
    for row in summary.rows:
        tools_str = ", ".join(row.tools_used) if row.tools_used else "(none)"
        lines.append(
            f"| {row.qid} | {row.category} | {row.steps_used} | {tools_str} | "
            f"{_fmt_flag(row.routing_ok)} | {_fmt_flag(row.retrieval_hit)} | "
            f"{_fmt_flag(row.keyword_ok)} | {_fmt_flag(row.refusal_ok)} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    """CLI entry point: `python eval/run_eval.py [--limit N]`."""
    parser = argparse.ArgumentParser(description="Run ps-knowledge-agent evaluation.")
    parser.add_argument(
        "--questions",
        type=Path,
        default=_REPO_ROOT / "eval" / "questions.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=_REPO_ROOT / "eval" / "results.md",
    )
    parser.add_argument("--limit", type=int, default=None, help="Evaluate only first N questions.")
    args = parser.parse_args()

    summary = run_evaluation(
        questions_path=args.questions,
        output_path=args.output,
        limit=args.limit,
    )
    print(format_report(summary))
    print(f"Saved results to {args.output}")


if __name__ == "__main__":
    main()
