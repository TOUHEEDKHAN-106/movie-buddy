"""Phase 2: Build enriched 1-title-1-chunk records with ChromaDB-safe metadata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG_PATH = ROOT_DIR / "data" / "processed" / "catalog.json"
DEFAULT_CHUNKS_PATH = ROOT_DIR / "data" / "processed" / "chunks.json"


def _build_fallback_search_text(record: dict[str, Any]) -> str:
    """Construct base semantic text only if search_text is ever missing."""
    parts = [
        f"{record.get('title', '')} ({record.get('release_year') or 'Unknown'}).",
        f"{record.get('language') or ''} {record.get('type') or ''}.",
    ]
    if record.get("genres"):
        parts.append(f"Genres: {record['genres']}.")
    if record.get("keywords"):
        parts.append(f"Keywords: {record['keywords']}.")
    if record.get("hook"):
        parts.append(str(record["hook"]))
    if record.get("overview"):
        parts.append(str(record["overview"]))
    return " ".join(p.strip() for p in parts if p and p.strip())


def build_chunk_text(record: dict[str, Any]) -> str:
    """Build vibe- and credit-enriched semantic text without diluting with filters/platforms."""
    base_text = (record.get("search_text") or "").strip() or _build_fallback_search_text(record)
    enrichments: list[str] = []

    if record.get("mood"):
        enrichments.append(f"Mood: {record['mood']}.")
    if record.get("themes"):
        enrichments.append(f"Themes: {record['themes']}.")
    if record.get("director_or_creator"):
        enrichments.append(f"Director/Creator: {record['director_or_creator']}.")
    if record.get("top_cast"):
        enrichments.append(f"Top Cast: {record['top_cast']}.")

    return f"{base_text} {' '.join(enrichments)}".strip() if enrichments else base_text


def build_chunk_metadata(record: dict[str, Any]) -> dict[str, str | int | float | bool]:
    """Build strictly primitive metadata (str, int, float, bool; zero None values) for ChromaDB."""
    return {
        "title_id": str(record["title_id"]),
        "type": str(record.get("type") or ""),
        "language": str(record.get("language") or ""),
        "industry": str(record.get("industry") or ""),
        "release_year": int(record["release_year"]) if record.get("release_year") is not None else -1,
        "era": str(record.get("era") or ""),
        "runtime_min": float(record["runtime_min"]) if record.get("runtime_min") is not None else -1.0,
        "length_bucket": str(record.get("length_bucket") or ""),
        "seasons": int(record["seasons"]) if record.get("seasons") is not None else 0,
        "certification_in": str(record.get("certification_in") or "Unknown"),
        "intensity": str(record.get("intensity") or ""),
        "free_to_watch": bool(record.get("free_to_watch", False)),
        "rating": float(record["rating"]) if record.get("rating") is not None else -1.0,
        "popularity": float(record["popularity"]) if record.get("popularity") is not None else 0.0,
        "vote_count": int(record["vote_count"]) if record.get("vote_count") is not None else 0,
        "data_as_of": str(record.get("data_as_of") or ""),
        "genres": str(record.get("genres") or ""),
        "mood": str(record.get("mood") or ""),
        "themes": str(record.get("themes") or ""),
        "watch_with": str(record.get("watch_with") or ""),
        "content_notes": str(record.get("content_notes") or ""),
        "platform_groups": ", ".join(record.get("platform_groups") or []),
        "access_types": ", ".join(record.get("access_types") or []),
    }


def build_chunks(
    catalog_path: Path = DEFAULT_CATALOG_PATH,
    output_path: Path = DEFAULT_CHUNKS_PATH,
) -> list[dict[str, Any]]:
    """Generate 1-title-1-chunk records from cleaned catalog.json and persist to chunks.json."""
    catalog: dict[str, dict[str, Any]] = json.loads(catalog_path.read_text(encoding="utf-8"))
    chunks: list[dict[str, Any]] = []

    for title_id, record in catalog.items():
        chunks.append(
            {
                "id": title_id,
                "text": build_chunk_text(record),
                "metadata": build_chunk_metadata(record),
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(chunks, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return chunks


if __name__ == "__main__":
    generated = build_chunks()
    print(f"Generated {len(generated)} chunks -> {DEFAULT_CHUNKS_PATH}")
