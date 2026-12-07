"""Phase 3 tests: verify FastEmbed embeddings & persistent ChromaDB at data/chroma."""

import chromadb

from src.ingest import (
    COLLECTION_NAME,
    DEFAULT_CHROMA_DIR,
    search_chroma,
)


def test_chroma_persists_3000_chunks_with_metadata() -> None:
    assert DEFAULT_CHROMA_DIR.is_dir()
    client = chromadb.PersistentClient(path=str(DEFAULT_CHROMA_DIR))
    collection = client.get_collection(name=COLLECTION_NAME)
    assert collection.count() == 3000

    sample = collection.get(
        ids=["m_687163"],
        include=["embeddings", "documents", "metadatas"],
    )
    assert sample["ids"] == ["m_687163"]
    assert len(sample["embeddings"][0]) == 384
    assert "Project Hail Mary" in sample["documents"][0]
    assert sample["metadatas"][0]["certification_in"] == "U/A 13+"


def test_family_thriller_vector_search() -> None:
    results = search_chroma(
        query_text="suspenseful family thriller safe to watch together with family",
        n_results=10,
        where={"certification_in": {"$nin": ["A", "Unknown"]}},
    )
    ids = results["ids"][0]
    metas = results["metadatas"][0]
    assert len(ids) > 0
    for meta in metas:
        assert meta["certification_in"] not in {"A", "Unknown"}
