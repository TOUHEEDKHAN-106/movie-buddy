"""Phase 2 tests: verify enriched 1-title-1-chunk output and ChromaDB-safe metadata."""

import json

from src.chunker import DEFAULT_CATALOG_PATH, DEFAULT_CHUNKS_PATH, build_chunks


def test_phase2_builds_3000_unique_chunks() -> None:
    chunks = build_chunks()
    assert len(chunks) == 3000
    assert DEFAULT_CHUNKS_PATH.is_file()

    catalog = json.loads(DEFAULT_CATALOG_PATH.read_text(encoding="utf-8"))
    chunk_ids = [c["id"] for c in chunks]
    assert len(set(chunk_ids)) == 3000
    assert set(chunk_ids) == set(catalog.keys())


def test_chunk_text_enrichment_and_length() -> None:
    chunks = json.loads(DEFAULT_CHUNKS_PATH.read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in chunks}

    # Check Project Hail Mary includes mood, themes, director, cast
    phm = by_id["m_687163"]
    assert "Mood: Thought provoking, Feel good, Hopeful." in phm["text"]
    assert "Themes: Friendship." in phm["text"]
    assert "Director/Creator: Phil Lord, Christopher Miller." in phm["text"]
    assert "Top Cast: Ryan Gosling, Sandra Hüller, James Ortiz." in phm["text"]
    # Structural/platform fields should NOT be stuffed into embedded text
    assert "Amazon Prime Video" not in phm["text"]
    assert "U/A 13+" not in phm["text"]

    # Every chunk fits comfortably below bge-small-en-v1.5 512-token window
    max_words = max(len(c["text"].split()) for c in chunks)
    assert max_words < 250


def test_chunk_metadata_is_strictly_primitive_no_none() -> None:
    chunks = json.loads(DEFAULT_CHUNKS_PATH.read_text(encoding="utf-8"))
    for chunk in chunks:
        meta = chunk["metadata"]
        assert meta["title_id"] == chunk["id"]
        assert meta["certification_in"] != ""
        for val in meta.values():
            assert val is not None
            assert isinstance(val, (str, int, float, bool))
