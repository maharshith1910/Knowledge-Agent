"""Offline tests for markdown chunking, FakeEmbedder, ChromaDB ingestion, and search."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from psagent import ingest, retriever
from psagent.config import Settings
from scripts.make_mock_data import write_markdown_docs


def test_chunk_text_overlap_and_validation() -> None:
    """Verify overlapping token windows and invalid chunk parameter checks."""
    text = " ".join(f"w{i}" for i in range(25))
    chunks = ingest.chunk_text(text, chunk_size=10, overlap=2)

    assert len(chunks) == 3
    assert chunks[0].split()[-2:] == chunks[1].split()[:2]
    assert chunks[1].split()[-2:] == chunks[2].split()[:2]
    assert ingest.chunk_text("   ", chunk_size=10, overlap=2) == []

    with pytest.raises(ValueError):
        ingest.chunk_text(text, chunk_size=0, overlap=0)
    with pytest.raises(ValueError):
        ingest.chunk_text(text, chunk_size=10, overlap=10)


def test_fake_embedder_deterministic_and_semantic() -> None:
    """Verify FakeEmbedder produces unit vectors and preserves keyword overlap."""
    embedder_a = ingest.FakeEmbedder(dimension=128)
    embedder_b = ingest.FakeEmbedder(dimension=128)

    vecs_a = embedder_a.embed(["NSR-API-429 rate limit exceeded", "Playwright locator guide"])
    vecs_b = embedder_b.embed(["NSR-API-429 rate limit exceeded", "Playwright locator guide"])

    assert vecs_a == vecs_b
    for vec in vecs_a:
        norm = math.sqrt(sum(v * v for v in vec))
        assert math.isclose(norm, 1.0, rel_tol=1e-6)

    query_vec = embedder_a.embed(["How to fix NSR-API-429 rate limit"])[0]
    sim_match = sum(a * b for a, b in zip(query_vec, vecs_a[0], strict=True))
    sim_other = sum(a * b for a, b in zip(query_vec, vecs_a[1], strict=True))
    assert sim_match > sim_other


def test_ingest_is_idempotent_and_cleans_stale_chunks(tmp_path: Path) -> None:
    """Verify repeated ingestion does not duplicate chunks and prunes deleted files."""
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    chroma_dir = tmp_path / "chroma_db"

    (docs_dir / "doc_a.md").write_text(" ".join(["alpha"] * 180), encoding="utf-8")
    (docs_dir / "doc_b.md").write_text(" ".join(["beta"] * 80), encoding="utf-8")

    settings = Settings(
        embedder="fake",
        docs_dir=docs_dir,
        chroma_dir=chroma_dir,
        collection_name="test_docs",
        chunk_size=100,
        chunk_overlap=20,
    )

    first = ingest.ingest_docs(settings=settings)
    second = ingest.ingest_docs(settings=settings)

    assert first["files"] == 2
    assert first["chunks"] == 3  # doc_a -> 2 chunks, doc_b -> 1 chunk
    assert first["total_in_collection"] == 3
    assert second["total_in_collection"] == 3
    assert second["removed_stale"] == 0

    (docs_dir / "doc_b.md").unlink()
    third = ingest.ingest_docs(settings=settings)
    assert third["files"] == 1
    assert third["chunks"] == 2
    assert third["removed_stale"] == 1
    assert third["total_in_collection"] == 2


def test_retriever_search_returns_relevant_chunks(tmp_path: Path) -> None:
    """Verify retriever.search returns text, source, chunk_index, and similarity score."""
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    chroma_dir = tmp_path / "chroma_db"

    (docs_dir / "02_erp_api_based_exchange_runbook.md").write_text(
        "NSR-API-429 Rate Limit Exceeded: respect Retry-After header and batch 500 records.",
        encoding="utf-8",
    )
    (docs_dir / "07_cognos_to_looker_migration_guide.md").write_text(
        "Cognos to Looker migration guide: validate numeric totals within $0.01.",
        encoding="utf-8",
    )
    (docs_dir / "09_incident_escalation_policy.md").write_text(
        "SEV-1 critical outage SLA requires 15 minute acknowledgement in war room.",
        encoding="utf-8",
    )

    settings = Settings(
        embedder="fake",
        docs_dir=docs_dir,
        chroma_dir=chroma_dir,
        collection_name="test_search",
        chunk_size=500,
        chunk_overlap=50,
    )
    ingest.ingest_docs(settings=settings)

    hits = retriever.search("NSR-API-429 rate limit Retry-After", k=2, settings=settings)

    assert len(hits) == 2
    assert hits[0].source == "02_erp_api_based_exchange_runbook.md"
    assert hits[0].chunk_index == 0
    assert "NSR-API-429" in hits[0].text
    assert hits[0].similarity >= hits[1].similarity
    assert 0.0 < hits[0].similarity <= 1.0001


def test_retriever_handles_empty_collection_and_invalid_k(tmp_path: Path) -> None:
    """Verify edge cases for empty vector store, blank query, and non-positive k."""
    settings = Settings(
        embedder="fake",
        chroma_dir=tmp_path / "empty_chroma",
        collection_name="empty_col",
    )

    assert retriever.search("anything", k=3, settings=settings) == []
    assert retriever.search("   ", k=3, settings=settings) == []

    with pytest.raises(ValueError):
        retriever.search("anything", k=0, settings=settings)


def test_build_embedder_validation() -> None:
    """Verify build_embedder selects FakeEmbedder, LocalEmbedder, or raises."""
    assert isinstance(ingest.build_embedder("fake"), ingest.FakeEmbedder)
    assert isinstance(ingest.build_embedder("local"), ingest.LocalEmbedder)
    with pytest.raises(ValueError):
        ingest.build_embedder("unknown")


def test_ingest_and_search_full_mock_corpus(tmp_path: Path) -> None:
    """Verify multi-chunk ingestion and retrieval across all 14 mock docs offline."""
    docs_dir = tmp_path / "docs"
    chroma_dir = tmp_path / "chroma_db"
    write_markdown_docs(docs_dir)

    settings = Settings(
        embedder="fake",
        docs_dir=docs_dir,
        chroma_dir=chroma_dir,
        collection_name="test_full_corpus",
        chunk_size=180,
        chunk_overlap=30,
    )
    stats = ingest.ingest_docs(settings=settings)
    assert stats["files"] == 14
    assert stats["chunks"] > 14

    hits_sla = retriever.search(
        "SEV-1 15 minutes acknowledgement #inc-war-room",
        k=3,
        settings=settings,
    )
    assert hits_sla
    assert hits_sla[0].source == "09_incident_escalation_policy.md"

    hits_pw = retriever.search("Playwright @quarantine wait_for_timeout", k=3, settings=settings)
    assert hits_pw
    assert hits_pw[0].source == "05_test_automation_playwright_guidelines.md"
