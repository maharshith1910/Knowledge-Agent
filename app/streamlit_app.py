"""Streamlit chat UI for the NorthStar Rev Professional Services knowledge agent.

Why this exists:
    Gives PS engineers and learners a visual chat interface where every answer
    includes an expandable "Agent trace" showing each tool call, its arguments,
    and a preview of what the tool returned.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# Ensure `streamlit run app/streamlit_app.py` resolves `src/psagent` without PYTHONPATH.
_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC_DIR = _REPO_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

import streamlit as st  # noqa: E402

from psagent.agent import AgentStep, run_agent  # noqa: E402
from psagent.config import Settings, load_settings  # noqa: E402
from psagent.ingest import ingest_docs  # noqa: E402

EXAMPLE_QUESTIONS: tuple[str, ...] = (
    "How do we fix error code NSR-FILE-204 in SFTP file exchange?",
    "What is the API rate limit and how should clients handle NSR-API-429?",
    "How many customers are in each tier (Enterprise, Strategic, Growth)?",
    (
        "What tier is Vanguard MedTech in, and how many quarterly advisory "
        "configuration hours does that tier include?"
    ),
    (
        "List two Cognos reports that duplicate a Looker report, and explain the "
        "30-day deprecation banner policy."
    ),
)


def format_friendly_error(exc: Exception) -> str:
    """Translate raw SDK/runtime exceptions into actionable user-facing guidance."""
    message = str(exc)
    lowered = message.lower()

    if "gemini_api_key" in lowered or ("api_key" in lowered and "required" in lowered):
        return (
            "Missing Gemini API key. Copy `.env.example` to `.env`, set `GEMINI_API_KEY`, "
            "and restart the app."
        )
    if "429" in lowered or "quota" in lowered or "resource_exhausted" in lowered:
        return (
            "The LLM API rate limit or quota was reached. Wait a moment and retry your "
            "question."
        )
    if "401" in lowered or "403" in lowered or "permission_denied" in lowered:
        return (
            "Authentication failed with the LLM provider. Verify `GEMINI_API_KEY` and "
            "`GEMINI_MODEL` in `.env`."
        )
    if "chroma" in lowered or "sqlite" in lowered or "not found" in lowered:
        return (
            f"Knowledge store issue: {message} Try clicking 'Re-run ingestion' in the "
            "sidebar or running `python scripts/make_mock_data.py`."
        )
    return f"Something went wrong while running the agent: {message}"


def _render_trace(trace: list[AgentStep], steps_used: int, stopped_reason: str) -> None:
    """Render an expandable view of every tool call made during an agent turn."""
    label = f"Agent trace ({len(trace)} tool calls, {steps_used} LLM steps)"
    with st.expander(label, expanded=False):
        if stopped_reason == "max_steps":
            st.warning("Stopped after reaching MAX_STEPS.")
        if not trace:
            st.caption("No tools were called for this response.")
            return
        for idx, step in enumerate(trace, start=1):
            st.markdown(f"**{idx}. Step {step.step} — `{step.tool_name}`**")
            st.code(json.dumps(step.arguments, indent=2), language="json")
            st.caption(f"Result preview: {step.result_preview}")


def _render_sidebar(settings: Settings) -> str | None:
    """Draw the sidebar with fictional-data notice, ingestion button, and examples."""
    selected_prompt: str | None = None
    with st.sidebar:
        st.header("NorthStar Rev PS Agent")
        st.info(
            "All playbooks, customer records, tickets, and BI reports in this demo "
            "are **100% fictional mock data** for NorthStar Rev."
        )
        st.caption(f"LLM: `{settings.llm_provider}` | Embedder: `{settings.embedder}`")

        if st.button("Re-run ingestion", use_container_width=True):
            with st.spinner("Indexing markdown docs into ChromaDB..."):
                try:
                    stats = ingest_docs(settings=settings)
                    st.success(
                        f"Indexed {stats['files']} docs ({stats['chunks']} chunks). "
                        f"Removed stale: {stats['removed_stale']}."
                    )
                except Exception as exc:  # noqa: BLE001 - show friendly UI error.
                    st.error(format_friendly_error(exc))

        if st.button("Clear chat", use_container_width=True):
            st.session_state["messages"] = []
            st.rerun()

        st.divider()
        st.subheader("Example questions")
        for idx, question in enumerate(EXAMPLE_QUESTIONS):
            if st.button(question, key=f"example_{idx}", use_container_width=True):
                selected_prompt = question

    return selected_prompt


def _handle_question(prompt: str, settings: Settings) -> None:
    """Append user prompt, invoke the agent safely, and record answer + trace."""
    st.session_state["messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking and querying knowledge sources..."):
            try:
                result = run_agent(prompt, settings=settings)
                st.markdown(result.final_answer)
                _render_trace(result.trace, result.steps_used, result.stopped_reason)
                st.session_state["messages"].append(
                    {
                        "role": "assistant",
                        "content": result.final_answer,
                        "trace": result.trace,
                        "steps_used": result.steps_used,
                        "stopped_reason": result.stopped_reason,
                    }
                )
            except Exception as exc:  # noqa: BLE001 - prevent raw tracebacks in chat UI.
                friendly = format_friendly_error(exc)
                st.error(friendly)
                st.session_state["messages"].append(
                    {
                        "role": "assistant",
                        "content": friendly,
                        "error": True,
                    }
                )


def main() -> None:
    """Entry point for the Streamlit chat application."""
    st.set_page_config(page_title="NorthStar Rev PS Assistant", layout="wide")
    st.title("NorthStar Rev — Professional Services Assistant")
    st.caption(
        "Ask about ERP runbooks, SLAs, Cognos-to-Looker migration, or live mock DB stats."
    )

    settings = load_settings()
    if "messages" not in st.session_state:
        st.session_state["messages"] = []

    example_clicked = _render_sidebar(settings)

    # Replay prior chat history including each turn's expandable agent trace.
    for msg in st.session_state["messages"]:
        with st.chat_message(msg["role"]):
            if msg.get("error"):
                st.error(msg["content"])
            else:
                st.markdown(msg["content"])
            if msg["role"] == "assistant" and "trace" in msg:
                _render_trace(
                    msg["trace"],
                    int(msg.get("steps_used", 0)),
                    str(msg.get("stopped_reason", "completed")),
                )

    typed_prompt: str | None = st.chat_input("Ask a question about NorthStar Rev PS...")
    active_prompt: Any = example_clicked or typed_prompt
    if isinstance(active_prompt, str) and active_prompt.strip():
        _handle_question(active_prompt.strip(), settings)


if __name__ == "__main__":
    main()
