"""Explicit multi-step agent loop for NorthStar Rev Professional Services Q&A.

Why this exists:
    Writing the tool-calling loop explicitly (rather than delegating to an SDK's
    automatic function-calling loop) gives us exact control over max steps,
    provider swapping (`FakeLLM` vs `GeminiLLM`), and structured execution traces.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Any

from psagent.config import Settings, load_settings
from psagent.llm import LLMProvider, build_llm
from psagent.tools import RegisteredTool, build_tools, execute_tool

MAX_STEPS = 6

SYSTEM_PROMPT = """You are the NorthStar Rev Professional Services Knowledge Assistant.
Answer questions accurately using ONLY the provided tools and retrieved evidence.

Tool selection rules:
1. Use `search_docs` for how-to steps, runbooks, error codes, SLAs, policies, and FAQs.
2. Use the SQLite database (`describe_database` + `run_sql`) for counts, statuses, metrics,
   customer lists, implementations, tickets, and BI report inventory.
3. Always call `describe_database` before writing your first `run_sql` query so you use exact
   table and column names.
4. If `search_docs` returns weak or irrelevant chunks, retry with a reworded search query or
   specific keywords/error codes. If `run_sql` returns an error, inspect it and fix the SQL.

Answer and citation rules:
- Cite every documentation fact inline as `[source: filename]` (for example,
  `[source: 02_erp_api_based_exchange_runbook.md]`).
- When answering from the database, show the exact SQL query you ran.
- If neither the docs nor the database contain enough evidence, say clearly that you do not know.
"""


@dataclass(frozen=True)
class AgentStep:
    """One executed tool call recorded in the agent's trace."""

    step: int
    tool_name: str
    arguments: dict[str, Any]
    result_preview: str
    raw_output: str = ""


@dataclass(frozen=True)
class AgentResult:
    """Final response and tool execution trace returned by `run_agent`."""

    final_answer: str
    trace: list[AgentStep]
    steps_used: int
    stopped_reason: str


def _preview_result(text: str, max_length: int = 160) -> str:
    """Collapse whitespace and truncate tool output for concise trace display."""
    compact = " ".join(text.split())
    if len(compact) <= max_length:
        return compact
    return compact[: max_length - 3] + "..."


def run_agent(
    question: str,
    *,
    llm: LLMProvider | None = None,
    settings: Settings | None = None,
    max_steps: int = MAX_STEPS,
    tool_registry: dict[str, RegisteredTool] | None = None,
) -> AgentResult:
    """Run the explicit tool-calling loop until final answer or `max_steps`."""
    if not question.strip():
        raise ValueError("question must not be empty")
    if max_steps <= 0:
        raise ValueError("max_steps must be positive")

    cfg = settings or load_settings()
    resolved_llm = llm or build_llm(cfg)
    registry = tool_registry or build_tools(cfg)
    tool_specs = [entry.spec for entry in registry.values()]

    messages: list[dict[str, Any]] = [{"role": "user", "content": question}]
    trace: list[AgentStep] = []

    for step_num in range(1, max_steps + 1):
        response = resolved_llm.generate(
            system_prompt=SYSTEM_PROMPT,
            messages=messages,
            tools=tool_specs,
        )

        if not response.tool_calls:
            return AgentResult(
                final_answer=response.text.strip(),
                trace=trace,
                steps_used=step_num,
                stopped_reason="completed",
            )

        messages.append(
            {
                "role": "assistant",
                "content": response.text,
                "tool_calls": list(response.tool_calls),
            }
        )

        for call in response.tool_calls:
            output = execute_tool(registry, call.name, call.arguments)
            trace.append(
                AgentStep(
                    step=step_num,
                    tool_name=call.name,
                    arguments=dict(call.arguments),
                    result_preview=_preview_result(output),
                    raw_output=output,
                )
            )
            messages.append(
                {
                    "role": "tool",
                    "name": call.name,
                    "call_id": call.call_id,
                    "content": output,
                }
            )

    return AgentResult(
        final_answer=(
            f"Stopped after reaching the maximum limit of {max_steps} steps without a final "
            "answer. Please refine the question or inspect the tool trace."
        ),
        trace=trace,
        steps_used=max_steps,
        stopped_reason="max_steps",
    )


def main() -> None:
    """CLI entry point: `python -m psagent.agent \"question\"`."""
    cfg = load_settings()
    parser = argparse.ArgumentParser(description="Ask the NorthStar Rev knowledge agent.")
    parser.add_argument("question", type=str, help="Question for the agent.")
    parser.add_argument("--max-steps", type=int, default=MAX_STEPS)
    args = parser.parse_args()

    result = run_agent(args.question, settings=cfg, max_steps=args.max_steps)
    print(result.final_answer)
    if result.trace:
        print(f"\nTrace ({len(result.trace)} tool calls, stopped={result.stopped_reason}):")
        for item in result.trace:
            print(
                f"  [step {item.step}] {item.tool_name}({item.arguments}) -> "
                f"{item.result_preview}"
            )


if __name__ == "__main__":
    main()
