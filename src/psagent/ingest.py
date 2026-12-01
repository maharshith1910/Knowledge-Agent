"""Document chunking, embedding, and idempotent ChromaDB ingestion pipeline.

Why this exists:
    Unstructured NorthStar Rev playbooks must be split into overlapping chunks
    and indexed in a persistent vector store so the agent can cite exact source
    documents and sections. Embedding providers sit behind a small protocol so
    tests run offline with `FakeEmbedder` while local runs use `all-MiniLM-L6-v2`.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from psagent.config import Settings, load_settings

LOCAL_EMBEDDING_MODEL = "all-MiniLM-L6-v2"


class Embedder(Protocol):
    """Minimal interface for text embedding backends."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Encode each text into an L2-normalized embedding vector."""
        ...


class FakeEmbedder:
    """Deterministic feature-hashing embedder for fast offline testing.

    Why feature hashing:
        Hashing individual words and hyphenated codes (like `NSR-API-429`) into
        a fixed-width vector preserves keyword overlap across queries and docs
        without downloading model weights or touching the network.
    """

    def __init__(self, dimension: int = 256) -> None:
        if dimension <= 0:
            raise ValueError("dimension must be positive")
        self.dimension = dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Convert each string into a deterministic unit-length float vector."""
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        lowered = text.lower()
        # Capture plain words and hyphenated codes (e.g. "nsr-api-429", "sev-1").
        tokens = re.findall(r"[a-z0-9]+", lowered) + re.findall(
            r"[a-z0-9]+(?:-[a-z0-9]+)+",
            lowered,
        )
        vector = [0.0] * self.dimension
        for token in tokens:
            # SHA-256 is deterministic across runs unlike Python's salted hash().
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "little") % self.dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vector[bucket] += sign

        norm = math.sqrt(sum(val * val for val in vector))
        if norm == 0.0:
            # Avoid zero-length vectors in cosine index if a chunk has no alphanumeric tokens.
            vector[0] = 1.0
            return vector
        return [val / norm for val in vector]


class LocalEmbedder:
    """SentenceTransformer embedder backed by `all-MiniLM-L6-v2`."""

    def __init__(self, model_name: str = LOCAL_EMBEDDING_MODEL) -> None:
        self.model_name = model_name
        self._model: Any = None

    def _get_model(self) -> Any:
        if self._model is None:
            # Lazy import keeps `EMBEDDER=fake` tests free of PyTorch startup cost.
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Encode texts into normalized float vectors via SentenceTransformer."""
        if not texts:
            return []
        vectors = self._get_model().encode(texts, normalize_embeddings=True)
        return [vec.tolist() for vec in vectors]


def build_embedder(embedder_kind: str) -> Embedder:
    """Instantiate the configured embedder (`local` or `fake`)."""
    normalized = embedder_kind.strip().lower()
    if normalized == "local":
        return LocalEmbedder()
    if normalized == "fake":
        return FakeEmbedder()
    raise ValueError(f"Unsupported EMBEDDER value: {embedder_kind!r}. Use 'local' or 'fake'.")


@dataclass(frozen=True)
class DocumentChunk:
    """Single overlapping text chunk ready for vector-store indexing."""

    chunk_id: str
    text: str
    source: str
    chunk_index: int


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """Split text into overlapping whitespace-token windows.

    Using whitespace tokens avoids tokenizer model downloads while keeping chunk
    sizes consistent across local and fake embedder modes.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and strictly less than chunk_size")

    tokens = text.split()
    if not tokens:
        return []

    chunks: list[str] = []
    step = chunk_size - overlap
    for start in range(0, len(tokens), step):
        end = start + chunk_size
        chunks.append(" ".join(tokens[start:end]))
        if end >= len(tokens):
            # Stop once the window reaches the end so we don't emit a redundant tail slice.
            break
    return chunks


def load_markdown_chunks(
    docs_dir: Path,
    chunk_size: int = 500,
    overlap: int = 50,
) -> list[DocumentChunk]:
    """Read and chunk every `.md` file in `docs_dir` in deterministic filename order."""
    if not docs_dir.exists():
        raise FileNotFoundError(f"Docs directory does not exist: {docs_dir}")

    chunks: list[DocumentChunk] = []
    for path in sorted(docs_dir.glob("*.md")):
        content = path.read_text(encoding="utf-8")
        for idx, chunk in enumerate(chunk_text(content, chunk_size=chunk_size, overlap=overlap)):
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{path.name}::chunk_{idx}",
                    text=chunk,
                    source=path.name,
                    chunk_index=idx,
                )
            )
    return chunks


def get_chroma_collection(chroma_dir: Path, collection_name: str = "ps_docs") -> Any:
    """Open or create a persistent ChromaDB collection configured for cosine similarity."""
    import chromadb

    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def ingest_docs(
    *,
    docs_dir: Path | None = None,
    chroma_dir: Path | None = None,
    collection_name: str | None = None,
    chunk_size: int | None = None,
    overlap: int | None = None,
    embedder: Embedder | None = None,
    settings: Settings | None = None,
) -> dict[str, int]:
    """Index all markdown docs into persistent ChromaDB idempotently."""
    cfg = settings or load_settings()
    resolved_docs = docs_dir or cfg.docs_dir
    resolved_chroma = chroma_dir or cfg.chroma_dir
    resolved_collection = collection_name or cfg.collection_name
    resolved_chunk_size = chunk_size if chunk_size is not None else cfg.chunk_size
    resolved_overlap = overlap if overlap is not None else cfg.chunk_overlap
    resolved_embedder = embedder or build_embedder(cfg.embedder)

    chunks = load_markdown_chunks(
        resolved_docs,
        chunk_size=resolved_chunk_size,
        overlap=resolved_overlap,
    )
    collection = get_chroma_collection(resolved_chroma, resolved_collection)

    current_ids = [chunk.chunk_id for chunk in chunks]
    existing_ids = set(collection.get(include=[])["ids"])
    stale_ids = sorted(existing_ids - set(current_ids))
    if stale_ids:
        # Remove leftover chunks if docs were deleted or chunk_size grew.
        collection.delete(ids=stale_ids)

    if chunks:
        embeddings = resolved_embedder.embed([chunk.text for chunk in chunks])
        collection.upsert(
            ids=current_ids,
            documents=[chunk.text for chunk in chunks],
            embeddings=embeddings,
            metadatas=[
                {"source": chunk.source, "chunk_index": chunk.chunk_index} for chunk in chunks
            ],
        )

    unique_sources = {chunk.source for chunk in chunks}
    return {
        "files": len(unique_sources),
        "chunks": len(chunks),
        "removed_stale": len(stale_ids),
        "total_in_collection": collection.count(),
    }


def main() -> None:
    """CLI entry point: `python -m psagent.ingest`."""
    cfg = load_settings()
    parser = argparse.ArgumentParser(description="Ingest NorthStar Rev markdown docs.")
    parser.add_argument("--docs-dir", type=Path, default=cfg.docs_dir)
    parser.add_argument("--chroma-dir", type=Path, default=cfg.chroma_dir)
    parser.add_argument("--collection", type=str, default=cfg.collection_name)
    parser.add_argument("--chunk-size", type=int, default=cfg.chunk_size)
    parser.add_argument("--overlap", type=int, default=cfg.chunk_overlap)
    parser.add_argument("--embedder", type=str, default=cfg.embedder)
    args = parser.parse_args()

    stats = ingest_docs(
        docs_dir=args.docs_dir,
        chroma_dir=args.chroma_dir,
        collection_name=args.collection,
        chunk_size=args.chunk_size,
        overlap=args.overlap,
        embedder=build_embedder(args.embedder),
        settings=cfg,
    )
    print(
        f"Ingested {stats['files']} files ({stats['chunks']} chunks) into "
        f"{args.chroma_dir} [{args.collection}]. "
        f"Removed stale: {stats['removed_stale']}. Total stored: {stats['total_in_collection']}."
    )


if __name__ == "__main__":
    main()
