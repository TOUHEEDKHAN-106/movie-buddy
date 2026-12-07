"""Phase 4 tests: verify two-stage hybrid retrieval, more-like, and filter relaxation."""

from src.retriever import SearchFilters, get_retriever


def test_multifilter_facts_free_and_runtime() -> None:
    retriever = get_retriever()
    filters = SearchFilters(
        type="Movie",
        languages=["Kannada", "Hindi"],
        max_runtime_min=120.0,
        free_to_watch=True,
        intensities=["Light"],
    )
    out = retriever.retrieve(
        query_text="light heartwarming story about friendship",
        filters=filters,
        limit=4,
    )
    assert out["matched"] is True
    assert 1 <= len(out["results"]) <= 4
    for r in out["results"]:
        assert r["type"] == "Movie"
        assert r["language"] in {"Kannada", "Hindi"}
        assert r["runtime_min"] is not None and 0 < r["runtime_min"] <= 120.0
        assert r["free_to_watch"] is True
        assert r["intensity"] == "Light"
        assert r["score"] > 0


def test_more_like_in_dataset_and_missing() -> None:
    retriever = get_retriever()
    out_found = retriever.retrieve(
        anchor_title="Iron Man",
        filters=SearchFilters(type="Movie"),
        limit=4,
    )
    assert out_found["matched"] is True
    assert len(out_found["results"]) == 4
    assert all(r["title_id"] != "m_1726" for r in out_found["results"])

    out_missing = retriever.retrieve(anchor_title="Totally Nonexistent Movie XYZ 999")
    assert out_missing["matched"] is False
    assert out_missing["status"] == "anchor_not_found"
    assert out_missing["results"] == []


def test_family_safe_excludes_unknown_and_a() -> None:
    retriever = get_retriever()
    out = retriever.retrieve(
        query_text="suspenseful thriller to watch with family",
        filters=SearchFilters(
            family_safe=True,
            genres=["Thriller"],
            watch_with=["Family"],
        ),
        limit=4,
    )
    assert out["matched"] is True
    for r in out["results"]:
        assert r["certification_in"] not in {"A", "Unknown"}


def test_zero_matches_triggers_relaxation_suggestions() -> None:
    retriever = get_retriever()
    out = retriever.retrieve(
        query_text="kannada sci-fi comedy",
        filters=SearchFilters(
            languages=["Kannada"],
            eras=["1930s"],
            free_to_watch=True,
        ),
        limit=4,
    )
    assert out["matched"] is False
    assert out["status"] == "no_matches"
    assert out["results"] == []
    assert len(out["relaxation_suggestions"]) >= 1
    assert all(s["unlocks_count"] > 0 for s in out["relaxation_suggestions"])
