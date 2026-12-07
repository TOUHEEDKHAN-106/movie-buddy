"""Phase 4: Deterministic two-stage hybrid retrieval using ChromaDB and catalog.json."""

from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.ingest import (
    COLLECTION_NAME,
    DEFAULT_CHROMA_DIR,
    DEFAULT_FASTEMBED_CACHE,
    get_chroma_collection,
    get_embedding_model,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG_PATH = ROOT_DIR / "data" / "processed" / "catalog.json"


@dataclass
class SearchFilters:
    """Structured filter constraints mapped to dataset metadata columns."""

    type: str | None = None
    languages: list[str] | None = None
    industries: list[str] | None = None
    eras: list[str] | None = None
    year_min: int | None = None
    year_max: int | None = None
    max_runtime_min: float | None = None
    min_runtime_min: float | None = None
    length_buckets: list[str] | None = None
    max_seasons: int | None = None
    free_to_watch: bool | None = None
    family_safe: bool = False
    allowed_certificates: list[str] | None = None
    intensities: list[str] | None = None
    platform_groups: list[str] | None = None
    watch_with: list[str] | None = None
    genres: list[str] | None = None
    exclude_content_notes: list[str] | None = None
    min_rating: float | None = None
    hidden_gem: bool = False


def _norm_text(value: str) -> str:
    """Normalize titles for case- and punctuation-insensitive lookup."""
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _dedupe_watch_options(options: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate Indian watch options by (platform_group, access_type, as_of)."""
    seen: set[tuple[str | None, str | None, str | None]] = set()
    unique: list[dict[str, Any]] = []
    for opt in options:
        key = (opt.get("platform_group"), opt.get("access_type"), opt.get("as_of"))
        if key not in seen:
            seen.add(key)
            unique.append(
                {
                    "platform_group": opt.get("platform_group"),
                    "access_type": opt.get("access_type"),
                    "region": opt.get("region", "IN"),
                    "as_of": opt.get("as_of"),
                }
            )
    return unique


def build_chroma_where(filters: SearchFilters) -> dict[str, Any] | None:
    """Build Stage 1 ChromaDB scalar metadata filter for facts, free, and runtime."""
    clauses: list[dict[str, Any]] = []

    if filters.type:
        clauses.append({"type": {"$eq": filters.type}})
    if filters.languages:
        clauses.append({"language": {"$in": filters.languages}})
    if filters.industries:
        clauses.append({"industry": {"$in": filters.industries}})
    if filters.eras:
        clauses.append({"era": {"$in": filters.eras}})
    if filters.year_min is not None:
        clauses.append({"release_year": {"$gte": int(filters.year_min)}})
    if filters.year_max is not None:
        clauses.append({"release_year": {"$gt": 0}})
        clauses.append({"release_year": {"$lte": int(filters.year_max)}})
    if filters.max_runtime_min is not None:
        clauses.append({"runtime_min": {"$gt": 0.0}})
        clauses.append({"runtime_min": {"$lte": float(filters.max_runtime_min)}})
    if filters.min_runtime_min is not None:
        clauses.append({"runtime_min": {"$gte": float(filters.min_runtime_min)}})
    if filters.length_buckets:
        clauses.append({"length_bucket": {"$in": filters.length_buckets}})
    if filters.max_seasons is not None:
        clauses.append({"seasons": {"$gt": 0}})
        clauses.append({"seasons": {"$lte": int(filters.max_seasons)}})
    if filters.free_to_watch is not None:
        clauses.append({"free_to_watch": {"$eq": bool(filters.free_to_watch)}})
    if filters.family_safe:
        clauses.append({"certification_in": {"$nin": ["A", "Unknown"]}})
    if filters.allowed_certificates:
        clauses.append({"certification_in": {"$in": filters.allowed_certificates}})
    if filters.intensities:
        clauses.append({"intensity": {"$in": filters.intensities}})
    if filters.min_rating is not None:
        clauses.append({"rating": {"$gte": float(filters.min_rating)}})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def matches_catalog_item(
    item: dict[str, Any],
    filters: SearchFilters,
    *,
    include_scalar: bool = False,
) -> bool:
    """Check multi-value Stage 2 filters (and optionally Stage 1 scalar filters)."""
    if include_scalar:
        if filters.type and item.get("type") != filters.type:
            return False
        if filters.languages and item.get("language") not in filters.languages:
            return False
        if filters.industries and item.get("industry") not in filters.industries:
            return False
        if filters.eras and item.get("era") not in filters.eras:
            return False
        year = item.get("release_year")
        if filters.year_min is not None and (year is None or year < filters.year_min):
            return False
        if filters.year_max is not None and (year is None or year <= 0 or year > filters.year_max):
            return False
        rt = item.get("runtime_min")
        if filters.max_runtime_min is not None and (rt is None or rt <= 0 or rt > filters.max_runtime_min):
            return False
        if filters.min_runtime_min is not None and (rt is None or rt < filters.min_runtime_min):
            return False
        if filters.length_buckets and item.get("length_bucket") not in filters.length_buckets:
            return False
        seasons = item.get("seasons")
        if filters.max_seasons is not None and (seasons is None or seasons <= 0 or seasons > filters.max_seasons):
            return False
        if filters.free_to_watch is not None and bool(item.get("free_to_watch")) is not filters.free_to_watch:
            return False
        cert = item.get("certification_in") or "Unknown"
        if filters.family_safe and cert in {"A", "Unknown"}:
            return False
        if filters.allowed_certificates and cert not in filters.allowed_certificates:
            return False
        if filters.intensities and item.get("intensity") not in filters.intensities:
            return False
        rating = item.get("rating")
        if filters.min_rating is not None and (rating is None or rating < filters.min_rating):
            return False

    if filters.platform_groups:
        item_pgs = set(item.get("platform_groups") or [])
        if not item_pgs.intersection(filters.platform_groups):
            return False
    if filters.watch_with:
        item_ww = {w.lower() for w in (item.get("watch_with_list") or [])}
        wanted_ww = {w.lower() for w in filters.watch_with}
        if not item_ww.intersection(wanted_ww):
            return False
    if filters.genres:
        item_genres = {g.lower() for g in (item.get("genres_list") or [])}
        wanted_genres = {g.lower() for g in filters.genres}
        if not item_genres.intersection(wanted_genres):
            return False
    if filters.exclude_content_notes:
        item_notes = {n.lower() for n in (item.get("content_notes_list") or [])}
        blocked = {n.lower() for n in filters.exclude_content_notes}
        if item_notes.intersection(blocked):
            return False

    return True


class MovieBuddyRetriever:
    """Thread-safe hybrid retriever backed by local FastEmbed, ChromaDB, and catalog.json."""

    def __init__(
        self,
        catalog_path: Path = DEFAULT_CATALOG_PATH,
        chroma_dir: Path = DEFAULT_CHROMA_DIR,
        collection_name: str = COLLECTION_NAME,
    ) -> None:
        if DEFAULT_FASTEMBED_CACHE.exists():
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
        self.catalog: dict[str, dict[str, Any]] = json.loads(
            catalog_path.read_text(encoding="utf-8")
        )
        self.collection = get_chroma_collection(
            chroma_dir=chroma_dir,
            collection_name=collection_name,
        )
        self.embedder = get_embedding_model()
        self._lock = threading.Lock()
        self._title_index: dict[str, list[str]] = {}
        for tid, item in self.catalog.items():
            for field in ("title", "original_title"):
                val = item.get(field)
                if val:
                    key = _norm_text(val)
                    self._title_index.setdefault(key, []).append(tid)

    def find_anchor_title(self, anchor_title: str) -> str | None:
        """Resolve a user-supplied title to a catalog title_id, or None if not in dataset."""
        key = _norm_text(anchor_title)
        if not key:
            return None
        matches = self._title_index.get(key)
        if matches:
            return matches[0]
        # Partial fallback if unambiguous substring match
        partial = [tid for tkey, tids in self._title_index.items() if key in tkey for tid in tids]
        if len(set(partial)) == 1:
            return partial[0]
        return None

    def probe_relaxations(
        self,
        filters: SearchFilters,
        exclude_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Suggest single-filter relaxations that unlock >= 1 match in catalog.json."""
        relax_fields = [
            ("free_to_watch", None, "Include paid subscription/rent/buy titles (remove free-only)"),
            ("platform_groups", None, "Allow any streaming platform in India"),
            ("max_runtime_min", None, "Relax maximum runtime limit"),
            ("length_buckets", None, "Relax length bucket"),
            ("max_seasons", None, "Relax season count limit"),
            ("eras", None, "Include titles from any era"),
            ("year_min", None, "Relax earliest release year"),
            ("year_max", None, "Relax latest release year"),
            ("intensities", None, "Allow any intensity (Light, Medium, or Heavy)"),
            ("watch_with", None, "Relax watch-with context"),
            ("genres", None, "Broaden genre filter"),
            ("languages", None, "Include other languages"),
            ("type", None, "Search both Movies and Series"),
            ("family_safe", False, "Include all age certificates (not just family-safe)"),
        ]
        suggestions: list[dict[str, Any]] = []
        base_dict = asdict(filters)

        for field_name, relaxed_val, label in relax_fields:
            current_val = base_dict.get(field_name)
            if not current_val:
                continue
            trial_dict = dict(base_dict)
            trial_dict[field_name] = relaxed_val
            trial_filters = SearchFilters(**trial_dict)
            match_count = sum(
                1
                for tid, item in self.catalog.items()
                if tid != exclude_id and matches_catalog_item(item, trial_filters, include_scalar=True)
            )
            if match_count > 0:
                suggestions.append(
                    {
                        "filter": field_name,
                        "suggestion": label,
                        "unlocks_count": match_count,
                    }
                )
        return suggestions

    def retrieve(
        self,
        query_text: str = "",
        filters: SearchFilters | None = None,
        anchor_title: str | None = None,
        limit: int = 5,
    ) -> dict[str, Any]:
        """Run two-stage hybrid retrieval and return top picks or relaxation advice."""
        active_filters = filters or SearchFilters()
        anchor_id: str | None = None

        if anchor_title:
            anchor_id = self.find_anchor_title(anchor_title)
            if anchor_id is None:
                return {
                    "matched": False,
                    "status": "anchor_not_found",
                    "message": f"'{anchor_title}' is not in the 3,000-title Movie Buddy dataset.",
                    "results": [],
                    "relaxation_suggestions": [],
                }

        # Pre-check exact matching IDs in catalog.json (takes ~1 ms) to prevent candidate starvation
        matching_ids = [
            tid
            for tid, item in self.catalog.items()
            if tid != anchor_id and matches_catalog_item(item, active_filters, include_scalar=True)
        ]

        if not matching_ids:
            return {
                "matched": False,
                "status": "no_matches",
                "message": "Nothing in the 3,000-title dataset matches all of your filters.",
                "results": [],
                "relaxation_suggestions": self.probe_relaxations(active_filters, exclude_id=anchor_id),
            }

        with self._lock:
            if anchor_id is not None:
                anchor_data = self.collection.get(ids=[anchor_id], include=["embeddings"])
                query_vec = list(anchor_data["embeddings"][0])
            else:
                effective_query = query_text.strip() or "popular engaging movie or series"
                query_vec = next(self.embedder.embed([effective_query])).tolist()

            where_clause = build_chroma_where(active_filters)
            pool_size = min(200, len(self.catalog))
            query_kwargs: dict[str, Any] = {
                "query_embeddings": [query_vec],
                "n_results": pool_size,
                "include": ["distances"],
            }
            if where_clause is not None:
                query_kwargs["where"] = where_clause

            raw = self.collection.query(**query_kwargs)

        raw_ids = raw["ids"][0] if raw.get("ids") else []
        raw_dists = raw["distances"][0] if raw.get("distances") else []

        matching_set = set(matching_ids)
        candidates: list[tuple[str, float]] = [
            (tid, max(0.0, 1.0 - float(dist)))
            for tid, dist in zip(raw_ids, raw_dists)
            if tid in matching_set
        ]

        # Guarantee zero false negatives if Stage 2 multi-value filters narrowed past pool_size
        if not candidates and matching_ids:
            with self._lock:
                exact_raw = self.collection.query(
                    query_embeddings=[query_vec],
                    n_results=min(len(matching_ids), 200),
                    where={"title_id": {"$in": matching_ids[:500]}},
                    include=["distances"],
                )
            candidates = [
                (tid, max(0.0, 1.0 - float(dist)))
                for tid, dist in zip(exact_raw["ids"][0], exact_raw["distances"][0])
            ]

        def _sort_key(pair: tuple[str, float]) -> tuple[float, float, float]:
            tid, sim = pair
            item = self.catalog[tid]
            rating_val = float(item["rating"]) if item.get("rating") is not None else 0.0
            if active_filters.hidden_gem:
                pop_val = -float(item.get("popularity") or 0.0)
                return (round(sim, 4), rating_val, pop_val)
            votes_val = float(item.get("vote_count") or 0)
            return (round(sim, 4), rating_val, votes_val)

        candidates.sort(key=_sort_key, reverse=True)
        top_candidates = candidates[:limit]

        results: list[dict[str, Any]] = []
        for tid, sim in top_candidates:
            item = self.catalog[tid]
            results.append(
                {
                    "title_id": tid,
                    "title": item["title"],
                    "type": item["type"],
                    "release_year": item["release_year"],
                    "language": item["language"],
                    "industry": item["industry"],
                    "runtime_min": item["runtime_min"],
                    "seasons": item["seasons"],
                    "certification_in": item["certification_in"],
                    "intensity": item["intensity"],
                    "genres": item["genres"],
                    "mood": item["mood"],
                    "themes": item["themes"],
                    "watch_with": item["watch_with"],
                    "rating": item["rating"],
                    "free_to_watch": item["free_to_watch"],
                    "hook": item["hook"],
                    "overview": item["overview"],
                    "watch_options": _dedupe_watch_options(item.get("watch_options") or []),
                    "tmdb_url": item["tmdb_url"],
                    "score": round(sim, 4),
                }
            )

        return {
            "matched": True,
            "status": "ok",
            "anchor_title_id": anchor_id,
            "total_matching_pool": len(matching_ids),
            "results": results,
            "relaxation_suggestions": [],
        }


@lru_cache(maxsize=1)
def get_retriever() -> MovieBuddyRetriever:
    """Return process-wide singleton retriever (stays warm under 512 MB RAM)."""
    return MovieBuddyRetriever()
