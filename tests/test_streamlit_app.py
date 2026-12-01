"""Offline tests for Streamlit UI helpers and safe module import."""

from __future__ import annotations

from app.streamlit_app import EXAMPLE_QUESTIONS, format_friendly_error


def test_streamlit_helpers_and_friendly_errors() -> None:
    """Verify example questions exist and API errors map to friendly messages."""
    assert len(EXAMPLE_QUESTIONS) >= 4
    assert "GEMINI_API_KEY" in format_friendly_error(
        ValueError("GEMINI_API_KEY is required when LLM_PROVIDER=gemini.")
    )
    assert "rate limit" in format_friendly_error(RuntimeError("429 RESOURCE_EXHAUSTED")).lower()
    assert "authentication failed" in format_friendly_error(RuntimeError("403 forbidden")).lower()
    assert "something went wrong" in format_friendly_error(RuntimeError("unexpected")).lower()
