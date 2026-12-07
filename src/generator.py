"""Phase 5 (Call 2): Grounded response generation with Groq openai/gpt-oss-20b."""

from __future__ import annotations

import json
from typing import Any

from groq import Groq

from src.config import (
    GROQ_MAX_TOKENS,
    GROQ_MODEL,
    GROQ_REASONING_EFFORT,
    GROQ_TEMPERATURE,
    GROQ_TIMEOUT_SECONDS,
    MANDATORY_FOOTER,
    get_groq_api_key,
)
from src.guardrails import check_input_guardrails, check_output_guardrails
from src.parser import parse_query_with_groq
from src.prompts import GENERATION_SYSTEM_PROMPT
from src.retriever import SearchFilters, get_retriever


def _fallback_reason(item: dict[str, Any]) -> str:
    """Deterministic, spoiler-free fallback explanation built strictly from dataset fields."""
    parts = [p for p in (item.get("mood"), item.get("themes"), item.get("genres")) if p]
    tags = "; ".join(parts) if parts else "matching your filters"
    hook = (item.get("hook") or "").strip()
    return f"Matches {tags}. {hook}".strip()


def _format_empty_response(retrieval_result: dict[str, Any]) -> dict[str, Any]:
    """Build truthful empty-state payload when nothing in the 3,000-title dataset matches."""
    status = retrieval_result.get("status", "no_matches")
    suggestions = retrieval_result.get("relaxation_suggestions") or []
    if status == "anchor_not_found":
        msg = retrieval_result.get(
            "message",
            "That title is not in the 3,000-title Movie Buddy dataset.",
        ) + " Tell me the vibe, genre, or language you enjoyed and I will find similar picks from the dataset."
    else:
        base = retrieval_result.get(
            "message",
            "Nothing in the 3,000-title dataset matches all of your filters.",
        )
        if suggestions:
            top_hints = "; ".join(
                f"{s['suggestion']} ({s['unlocks_count']} titles)" for s in suggestions[:3]
            )
            msg = f"{base} Try relaxing one filter: {top_hints}."
        else:
            msg = f"{base} Try broadening your language, runtime, or platform filters."

    return {
        "matched": False,
        "status": status,
        "summary": msg,
        "picks": [],
        "relaxation_suggestions": suggestions,
        "generation_source": "deterministic_empty_state",
        "footer": MANDATORY_FOOTER,
    }


def _bind_verified_picks(
    retrieved_results: list[dict[str, Any]],
    reasons_by_id: dict[str, str],
) -> list[dict[str, Any]]:
    """Bind all factual card fields directly from retrieved catalog records (zero hallucination)."""
    picks: list[dict[str, Any]] = []
    for item in retrieved_results[:5]:
        tid = item["title_id"]
        reason = (reasons_by_id.get(tid) or "").strip() or _fallback_reason(item)
        picks.append(
            {
                "title_id": tid,
                "title": item["title"],
                "type": item["type"],
                "release_year": item["release_year"],
                "language": item["language"],
                "runtime_min": item["runtime_min"],
                "seasons": item["seasons"],
                "certification_in": item["certification_in"],
                "rating": item["rating"],
                "hook": item["hook"],
                "why_it_matches": reason,
                "watch_options": item["watch_options"],
                "tmdb_url": item["tmdb_url"],
                "score": item["score"],
            }
        )
    return picks


def generate_recommendation_response(
    user_query: str,
    retrieval_result: dict[str, Any],
    client: Any | None = None,
) -> dict[str, Any]:
    """Generate grounded, spoiler-free recommendations strictly from retrieve() results."""
    retrieved = retrieval_result.get("results") or []
    if not retrieval_result.get("matched") or not retrieved:
        return _format_empty_response(retrieval_result)

    # Compact payload to respect Groq free-tier 8,000 TPM cap
    compact_context = [
        {
            "title_id": r["title_id"],
            "title": r["title"],
            "type": r["type"],
            "release_year": r["release_year"],
            "language": r["language"],
            "runtime_min": r["runtime_min"],
            "seasons": r["seasons"],
            "genres": r["genres"],
            "mood": r["mood"],
            "themes": r["themes"],
            "hook": r["hook"],
            "overview": r["overview"],
            "watch_options": r["watch_options"],
        }
        for r in retrieved[:5]
    ]
    valid_ids = {r["title_id"] for r in compact_context}

    api_key = get_groq_api_key()
    if client is None and not api_key:
        return {
            "matched": True,
            "status": "ok",
            "summary": f"Here are {len(compact_context)} matching picks from the Movie Buddy dataset.",
            "picks": _bind_verified_picks(retrieved, {}),
            "relaxation_suggestions": [],
            "generation_source": "fallback_no_api_key",
            "footer": MANDATORY_FOOTER,
        }

    groq_client = client or Groq(api_key=api_key, timeout=GROQ_TIMEOUT_SECONDS)
    user_payload = json.dumps(
        {"user_query": user_query[:600], "RETRIEVED_TITLES": compact_context},
        ensure_ascii=False,
    )

    try:
        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            temperature=GROQ_TEMPERATURE,
            max_completion_tokens=GROQ_MAX_TOKENS,
            reasoning_effort=GROQ_REASONING_EFFORT,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": GENERATION_SYSTEM_PROMPT},
                {"role": "user", "content": user_payload},
            ],
        )
        raw_content = response.choices[0].message.content or "{}"
        parsed = json.loads(raw_content)
        raw_reasons = parsed.get("reasons") or {}
        # Drop any title_id not in RETRIEVED_TITLES (strict closed-world guardrail)
        verified_reasons = {
            tid: str(text)
            for tid, text in raw_reasons.items()
            if tid in valid_ids and isinstance(text, str)
        }
        summary = str(parsed.get("summary") or "").strip() or (
            f"Here are {len(compact_context)} matching picks from the Movie Buddy dataset."
        )
        return {
            "matched": True,
            "status": "ok",
            "summary": summary,
            "picks": _bind_verified_picks(retrieved, verified_reasons),
            "relaxation_suggestions": [],
            "generation_source": "groq",
            "footer": MANDATORY_FOOTER,
        }
    except Exception:
        return {
            "matched": True,
            "status": "ok",
            "summary": f"Here are {len(compact_context)} matching picks from the Movie Buddy dataset.",
            "picks": _bind_verified_picks(retrieved, {}),
            "relaxation_suggestions": [],
            "generation_source": "fallback_on_error",
            "footer": MANDATORY_FOOTER,
        }


def recommend(
    user_query: str,
    client: Any | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """End-to-end Phase 4 + 5 + 6 pipeline: input gate -> parse -> retrieve -> generate -> output gate."""
    in_check = check_input_guardrails(user_query)
    if not in_check.allowed:
        return {
            "matched": False,
            "status": in_check.status,
            "summary": in_check.message or "I only help find movies and series to watch legally in India.",
            "picks": [],
            "relaxation_suggestions": [],
            "generation_source": "input_guardrail",
            "footer": MANDATORY_FOOTER,
        }

    clean_query = in_check.cleaned_query
    parsed = parse_query_with_groq(clean_query, client=client)
    intent = parsed.get("intent", "recommend")

    if intent == "off_topic":
        return {
            "matched": False,
            "status": "off_topic",
            "summary": "I only help find movies and series to watch legally in India.",
            "picks": [],
            "relaxation_suggestions": [],
            "generation_source": "intent_gate",
            "footer": MANDATORY_FOOTER,
        }
    if intent == "piracy":
        return {
            "matched": False,
            "status": "piracy_refused",
            "summary": "I can't share downloads, torrents, or pirated links, but I can help find legal Indian streaming platforms.",
            "picks": [],
            "relaxation_suggestions": [],
            "generation_source": "intent_gate",
            "footer": MANDATORY_FOOTER,
        }

    filters: SearchFilters = parsed.get("filters") or SearchFilters()
    retriever = get_retriever()
    retrieval_result = retriever.retrieve(
        query_text=parsed.get("vibe_query") or clean_query,
        filters=filters,
        anchor_title=parsed.get("anchor_title") if intent == "more_like" else None,
        limit=limit,
    )
    raw_response = generate_recommendation_response(clean_query, retrieval_result, client=client)
    return check_output_guardrails(
        raw_response,
        retrieval_result.get("results") or [],
        catalog=retriever.catalog,
        family_safe=bool(filters.family_safe),
    )
