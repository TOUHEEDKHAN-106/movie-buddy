"""Phase 3: Embed chunks locally with FastEmbed (ONNX) and persist in ChromaDB."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import chromadb
from fastembed import TextEmbedding

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CHUNKS_PATH = ROOT_DIR / "data" / "processed" / "chunks.json"
DEFAULT_CHROMA_DIR = ROOT_DIR / "data" / "chroma"
DEFAULT_FASTEMBED_CACHE = ROOT_DIR / ".fastembed_cache"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"
COLLECTION_NAME = "movie_buddy_titles"


def get_embedding_model(
    model_name: str = EMBEDDING_MODEL_NAME,
    cache_dir: Path = DEFAULT_FASTEMBED_CACHE,
) -> TextEmbedding:
    """Initialize local CPU ONNX FastEmbed model (zero PyTorch, zero API key)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    return TextEmbedding(model_name=model_name, cache_dir=str(cache_dir), threads=1)


def open_chroma_collection(chroma_dir: Path, collection_name: str) -> chromadb.Collection:
    """Serve the existing index. Only the ingestion command may create a collection."""
    if not (chroma_dir / "chroma.sqlite3").is_file():
        raise RuntimeError("The bundled movie index is missing.")
    return chromadb.PersistentClient(path=str(chroma_dir)).get_collection(name=collection_name)


def get_chroma_collection(
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
) -> chromadb.Collection:
    """Open or create a persistent local ChromaDB cosine collection."""
    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def ingest_chunks_to_chroma(
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
    batch_size: int = 128,
) -> dict[str, Any]:
    """Embed all chunks with FastEmbed and upsert idempotently into local ChromaDB."""
    chunks: list[dict[str, Any]] = json.loads(chunks_path.read_text(encoding="utf-8"))
    model = get_embedding_model()
    collection = get_chroma_collection(chroma_dir=chroma_dir, collection_name=collection_name)

    embedding_dim = 0
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        ids = [item["id"] for item in batch]
        documents = [item["text"] for item in batch]
        metadatas = [item["metadata"] for item in batch]
        embeddings = [vec.tolist() for vec in model.embed(documents, batch_size=batch_size)]
        if embeddings and not embedding_dim:
            embedding_dim = len(embeddings[0])

        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    return {
        "count": collection.count(),
        "collection_name": collection_name,
        "chroma_dir": str(chroma_dir),
        "embedding_model": EMBEDDING_MODEL_NAME,
        "embedding_dim": embedding_dim,
    }


def search_chroma(
    query_text: str,
    n_results: int = 5,
    where: dict[str, Any] | None = None,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
    model: TextEmbedding | None = None,
) -> dict[str, Any]:
    """Query persistent ChromaDB locally on CPU using FastEmbed query embedding."""
    embedder = model or get_embedding_model()
    query_vec = next(embedder.embed([query_text])).tolist()
    collection = get_chroma_collection(chroma_dir=chroma_dir, collection_name=collection_name)
    kwargs: dict[str, Any] = {
        "query_embeddings": [query_vec],
        "n_results": n_results,
        "include": ["metadatas", "documents", "distances"],
    }
    if where:
        kwargs["where"] = where
    return collection.query(**kwargs)


if __name__ == "__main__":
    summary = ingest_chunks_to_chroma()
    print(json.dumps(summary, indent=2))
