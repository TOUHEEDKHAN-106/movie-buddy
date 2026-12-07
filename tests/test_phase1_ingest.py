"""Phase 1 tests: verify all 4 workbook sheets load, clean, and join properly."""

import json
from pathlib import Path

from src.data_loader import DEFAULT_PROCESSED_DIR, load_and_clean_workbook


def test_phase1_loads_cleans_and_saves_all_sheets() -> None:
    result = load_and_clean_workbook()
    counts = result["counts"]

    assert counts["Titles"] == 3000
    assert counts["Where to watch"] == 8886
    assert counts["Data dictionary"] == 46
    assert counts["Sources and credits"] == 5
    assert counts["Catalog (joined)"] == 3000

    for fname in (
        "titles_clean.json",
        "where_to_watch_clean.json",
        "data_dictionary.json",
        "sources_and_credits.json",
        "catalog.json",
    ):
        assert (DEFAULT_PROCESSED_DIR / fname).is_file()


def test_certification_normalization_and_unknown_guardrail() -> None:
    catalog = json.loads((DEFAULT_PROCESSED_DIR / "catalog.json").read_text(encoding="utf-8"))
    certs = [item["certification_in"] for item in catalog.values()]

    # EC-ING-01 & EC-ING-02: no empty/None, no trailing spaces, no raw 'U/A'
    assert all(isinstance(c, str) and c != "" for c in certs)
    assert "UA " not in certs
    assert "U/A" not in certs
    assert certs.count("Unknown") == 1226


def test_booleans_and_watch_options_joined() -> None:
    catalog = json.loads((DEFAULT_PROCESSED_DIR / "catalog.json").read_text(encoding="utf-8"))

    movies = sum(1 for item in catalog.values() if item["type"] == "Movie")
    series = sum(1 for item in catalog.values() if item["type"] == "Series")
    assert movies == 2477
    assert series == 523

    for item in catalog.values():
        assert isinstance(item["free_to_watch"], bool)
        assert isinstance(item["has_plot"], bool)
        assert item["has_plot"] is True
        # Every title has >= 1 Indian watch option with platform_group, access_type, as_of
        assert len(item["watch_options"]) >= 1
        assert len(item["platform_groups"]) >= 1
        for opt in item["watch_options"]:
            assert opt["region"] == "IN"
            assert opt["platform_group"]
            assert opt["access_type"]
            assert opt["as_of"] == "2026-11-21"
