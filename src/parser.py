"""Phase 5 (Call 1): Natural-language query & filter parser using Groq + fallback."""

from __future__ import annotations

import json
import re
from typing import Any

from groq import Groq

from src.config import (
    GROQ_MAX_TOKENS,
    GROQ_MODEL,
    GROQ_REASONING_EFFORT,
    GROQ_TEMPERATURE,
    GROQ_TIMEOUT_SECONDS,
    get_groq_api_key,
)
from src.prompts import PARSER_SYSTEM_PROMPT
from src.retriever import SearchFilters

LANGUAGE_ALIASES: dict[str, str] = {
    "kannada": "Kannada",
    "sandalwood": "Kannada",
    "hindi": "Hindi",
    "bollywood": "Hindi",
    "tamil": "Tamil",
    "kollywood": "Tamil",
    "telugu": "Telugu",
    "tollywood": "Telugu",
    "malayalam": "Malayalam",
    "mollywood": "Malayalam",
    "english": "English",
    "hollywood": "English",
    "korean": "Korean",
    "k-drama": "Korean",
    "kdrama": "Korean",
    "japanese": "Japanese",
    "anime": "Japanese",
    "spanish": "Spanish",
    "french": "French",
}

PLATFORM_ALIASES: dict[str, str] = {
    "netflix": "Netflix",
    "amazon prime": "Amazon Prime Video",
    "prime video": "Amazon Prime Video",
    "hotstar": "JioHotstar",
    "jiohotstar": "JioHotstar",
    "zee5": "ZEE5",
    "sonyliv": "SonyLIV",
    "sony liv": "SonyLIV",
    "youtube": "YouTube",
    "apple tv": "Apple TV",
    "sun nxt": "Sun NXT",
    "mx player": "MX Player",
    "aha": "aha",
    "mubi": "MUBI",
    "crunchyroll": "Crunchyroll",
    "lionsgate": "Lionsgate Play",
}

GENRE_ALIASES: dict[str, str] = {
    "thriller": "Thriller",
    "comedy": "Comedy",
    "drama": "Drama",
    "action": "Action",
    "romance": "Romance",
    "romantic": "Romance",
    "horror": "Horror",
    "sci-fi": "Science Fiction",
    "scifi": "Science Fiction",
    "science fiction": "Science Fiction",
    "mystery": "Mystery",
    "crime": "Crime",
    "animation": "Animation",
    "animated": "Animation",
    "adventure": "Adventure",
    "documentary": "Documentary",
    "family": "Family",
}


def fallback_parse_query(user_query: str) -> dict[str, Any]:
    """Deterministic keyword parser used when Groq is unavailable or rate-limited."""
    q = user_query.strip()
    lower = q.lower()

    if any(tok in lower for tok in ("torrent", "pirated", "telegram link", "free mkv", "download movie")):
        return {"intent": "piracy", "anchor_title": None, "vibe_query": q, "filters": SearchFilters()}

    more_like = re.search(r"more\s+like\s+([a-z0-9\s:'\-&]+?)(?:\s+(?:on|in|but|under|from|with)\b|$)", lower)
    intent = "more_like" if more_like else "recommend"
    anchor_title = more_like.group(1).strip(" .?!\"'") if more_like else None

    media_type = None
    if re.search(r"\b(series|show|shows|web series|kdrama|k-drama)\b", lower):
        media_type = "Series"
    elif re.search(r"\b(movie|movies|film|films)\b", lower):
        media_type = "Movie"

    languages = sorted({lang for alias, lang in LANGUAGE_ALIASES.items() if re.search(rf"\b{re.escape(alias)}\b", lower)}) or None
    platforms = sorted({pg for alias, pg in PLATFORM_ALIASES.items() if alias in lower}) or None
    genres = sorted({g for alias, g in GENRE_ALIASES.items() if re.search(rf"\b{re.escape(alias)}\b", lower)}) or None

    max_runtime_min = None
    hrs_match = re.search(r"(?:under|less than|within|below|<)\s*(\d+(?:\.\d+)?)\s*(?:hr|hrs|hour|hours)\b", lower)
    mins_match = re.search(r"(?:under|less than|within|below|<)\s*(\d+)\s*(?:min|mins|minutes)\b", lower)
    if hrs_match:
        max_runtime_min = float(hrs_match.group(1)) * 60.0
    elif mins_match:
        max_runtime_min = float(mins_match.group(1))

    free_to_watch = True if re.search(r"\bfree(?:\s+to\s+watch|\s+with\s+ads)?\b", lower) else None
    family_safe = bool(re.search(r"\b(family|kids?|children|u-rated|family-safe|family safe)\b", lower))

    intensities = None
    for lvl in ("Light", "Medium", "Heavy"):
        if re.search(rf"\b{lvl.lower()}\b", lower):
            intensities = [lvl]
            break

    watch_with = [w for w in ("Family", "Friends", "Alone", "Date") if re.search(rf"\b{w.lower()}\b", lower)] or None
    eras = [f"{m}s" for m in re.findall(r"\b(19\d0|20\d0)s\b", lower)] or None

    exclude_notes: list[str] = []
    if re.search(r"\b(no|avoid|without)\s+gore\b", lower):
        exclude_notes.append("Gore")
    if re.search(r"\b(no|avoid|without)\s+violence\b", lower):
        exclude_notes.append("Violence")

    filters = SearchFilters(
        type=media_type,
        languages=languages,
        eras=eras,
        max_runtime_min=max_runtime_min,
        free_to_watch=free_to_watch,
        family_safe=family_safe,
        intensities=intensities,
        platform_groups=platforms,
        watch_with=watch_with,
        genres=genres,
        exclude_content_notes=exclude_notes or None,
        hidden_gem=("hidden gem" in lower or "underrated" in lower),
    )
    return {
        "intent": intent,
        "anchor_title": anchor_title,
        "vibe_query": q,
        "filters": filters,
        "parser_source": "fallback",
    }


def _filters_from_dict(data: dict[str, Any]) -> SearchFilters:
    """Convert raw parsed JSON dict into validated SearchFilters."""
    return SearchFilters(
        type=data.get("type") if data.get("type") in {"Movie", "Series"} else None,
        languages=data.get("languages") or None,
        eras=data.get("eras") or None,
        max_runtime_min=float(data["max_runtime_min"]) if data.get("max_runtime_min") is not None else None,
        max_seasons=int(data["max_seasons"]) if data.get("max_seasons") is not None else None,
        free_to_watch=data.get("free_to_watch") if isinstance(data.get("free_to_watch"), bool) else None,
        family_safe=bool(data.get("family_safe", False)),
        intensities=data.get("intensities") or None,
        platform_groups=data.get("platform_groups") or None,
        watch_with=data.get("watch_with") or None,
        genres=data.get("genres") or None,
        exclude_content_notes=data.get("exclude_content_notes") or None,
        hidden_gem=bool(data.get("hidden_gem", False)),
    )


def parse_query_with_groq(user_query: str, client: Any | None = None) -> dict[str, Any]:
    """Parse natural-language query into intent + SearchFilters using Groq gpt-oss-20b."""
    api_key = get_groq_api_key()
    if client is None and not api_key:
        return fallback_parse_query(user_query)

    groq_client = client or Groq(api_key=api_key, timeout=GROQ_TIMEOUT_SECONDS)
    try:
        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            temperature=GROQ_TEMPERATURE,
            max_completion_tokens=GROQ_MAX_TOKENS,
            reasoning_effort=GROQ_REASONING_EFFORT,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": PARSER_SYSTEM_PROMPT},
                {"role": "user", "content": user_query[:1000]},
            ],
        )
        content = response.choices[0].message.content or "{}"
        parsed = json.loads(content)
        return {
            "intent": parsed.get("intent", "recommend"),
            "anchor_title": parsed.get("anchor_title"),
            "vibe_query": (parsed.get("vibe_query") or user_query).strip(),
            "filters": _filters_from_dict(parsed),
            "parser_source": "groq",
        }
    except Exception:
        return fallback_parse_query(user_query)
