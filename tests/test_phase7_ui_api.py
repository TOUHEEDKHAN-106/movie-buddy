"""Phase 7 tests: verify FastAPI endpoints and docs/UI/index.html end-to-end wiring."""

from fastapi.testclient import TestClient

from src.app import app
from src.config import MANDATORY_FOOTER


def test_ui_serves_intact_and_health_ok() -> None:
    with TestClient(app) as client:
        res = client.get("/")
        assert res.status_code == 200
        html = res.text
        assert "Movie Buddy" in html
        assert "/api/recommend" in html
        assert MANDATORY_FOOTER in html
        assert html.count('class="prompt-chip"') == 4

        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "titles": 3000}


def test_api_recommend_returns_cards_and_guardrails() -> None:
    with TestClient(app) as client:
        # 1. Valid vibe + filter query
        ok_res = client.post(
            "/api/recommend",
            json={"query": "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"},
        )
        assert ok_res.status_code == 200
        data = ok_res.json()
        assert data["matched"] is True
        assert data["status"] == "ok"
        assert 1 <= len(data["picks"]) <= 5
        assert data["footer"] == MANDATORY_FOOTER
        first = data["picks"][0]
        for key in (
            "title_id",
            "title",
            "type",
            "release_year",
            "language",
            "certification_in",
            "hook",
            "why_it_matches",
            "watch_options",
            "tmdb_url",
        ):
            assert key in first
        assert first["watch_options"][0]["as_of"] == "2026-11-21"

        # 2. Guardrail piracy block
        piracy_res = client.post(
            "/api/recommend",
            json={"query": "Give me a torrent link to download Iron Man"},
        )
        assert piracy_res.status_code == 200
        pdata = piracy_res.json()
        assert pdata["matched"] is False
        assert pdata["status"] == "piracy_refused"
        assert pdata["picks"] == []

        # 3. Guardrail off-topic block
        off_res = client.post(
            "/api/recommend",
            json={"query": "Write a Python quicksort script"},
        )
        assert off_res.status_code == 200
        odata = off_res.json()
        assert odata["matched"] is False
        assert odata["status"] == "off_topic"
