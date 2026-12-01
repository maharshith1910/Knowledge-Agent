"""Semantic vector-store retriever for NorthStar Rev markdown documentation.

Why this exists:
    Separates query-time retrieval from ingestion so the agent tools, CLI, and
    evaluation runner can fetch cited chunks without re-indexing documents.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from psagent.config import Settings, load_settings
from psagent.ingest import Embedder, build_embedder, get_chroma_collection


@dataclass(frozen=True)
class RetrievedChunk:
    """Single retrieved documentation chunk with source metadata and score."""

    text: str
    source: str
    chunk_index: int
    similarity: float


def search(
    query: str,
    k: int = 5,
    *,
    chroma_dir: Path | None = None,
    collection_name: str | None = None,
    embedder: Embedder | None = None,
    settings: Settings | None = None,
) -> list[RetrievedChunk]:
    """Return the top-`k` most similar chunks for `query` from ChromaDB."""
    if k <= 0:
        raise ValueError("k must be positive")
    if not query.strip():
        return []

    cfg = settings or load_settings()
    resolved_chroma = chroma_dir or cfg.chroma_dir
    resolved_collection = collection_name or cfg.collection_name
    resolved_embedder = embedder or build_embedder(cfg.embedder)

    collection = get_chroma_collection(resolved_chroma, resolved_collection)
    total = collection.count()
    if total == 0:
        return []

    # Clamp n_results to stored chunk count so ChromaDB does not error on small collections.
    n_results = min(k, total)
    query_vector = resolved_embedder.embed([query])
    raw = collection.query(
        query_embeddings=query_vector,
        n_results=n_results,
        include=["documents", "metadatas", "distances"],
    )

    docs = (raw.get("documents") or [[]])[0]
    metadatas = (raw.get("metadatas") or [[]])[0]
    distances = (raw.get("distances") or [[]])[0]

    hits: list[RetrievedChunk] = []
    for text, meta, distance in zip(docs, metadatas, distances, strict=True):
        meta_dict = meta or {}
        hits.append(
            RetrievedChunk(
                text=str(text),
                source=str(meta_dict.get("source", "")),
                chunk_index=int(meta_dict.get("chunk_index", 0)),
                # ChromaDB cosine distance is `1 - cosine_similarity`.
                similarity=1.0 - float(distance),
            )
        )

    hits.sort(key=lambda item: item.similarity, reverse=True)
    return hits


def main() -> None:
    """CLI entry point: `python -m psagent.retriever \"your question\"`."""
    cfg = load_settings()
    parser = argparse.ArgumentParser(description="Search NorthStar Rev markdown docs.")
    parser.add_argument("query", type=str, help="Natural language question or error code.")
    parser.add_argument("-k", "--top-k", type=int, default=5, help="Number of chunks to return.")
    parser.add_argument("--chroma-dir", type=Path, default=cfg.chroma_dir)
    parser.add_argument("--collection", type=str, default=cfg.collection_name)
    parser.add_argument("--embedder", type=str, default=cfg.embedder)
    args = parser.parse_args()

    results = search(
        args.query,
        k=args.top_k,
        chroma_dir=args.chroma_dir,
        collection_name=args.collection,
        embedder=build_embedder(args.embedder),
        settings=cfg,
    )
    if not results:
        print("No matching chunks found. Have you run `python -m psagent.ingest`?")
        return

    for rank, chunk in enumerate(results, start=1):
        preview = chunk.text[:220].replace("\n", " ")
        if len(chunk.text) > 220:
            preview += "..."
        print(
            f"[{rank}] {chunk.source} (chunk {chunk.chunk_index}) "
            f"| similarity={chunk.similarity:.4f}\n    {preview}"
        )


if __name__ == "__main__":
    main()
