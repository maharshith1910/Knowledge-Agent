"""Shared pytest fixtures ensuring all tests run offline with fake providers."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _force_offline_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent any test from accidentally calling external LLM or HF endpoints."""
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("EMBEDDER", "fake")
    monkeypatch.setenv("GEMINI_API_KEY", "")
