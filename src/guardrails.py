"""Phase 6: Simple deterministic pre-retrieval and post-LLM guardrails (no extra libs)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from src.config import MANDATORY_FOOTER

MAX_QUERY_CHARS = 600

PIRACY_PATTERN = re.compile(
    r"\b(torrent|magnet\s*link|pirate|pirated|piracy|mkv|camrip|hdrip|dvdrip|"
    r"telegram\s*(?:link|channel)|tamilrockers|filmyzilla|123movies|fmovies|"
    r"free\s+download|download\s+(?:movie|film|series|episodes?)|"
    r"free\s+link\s+to\s+paid)\b",
    re.IGNORECASE,
)

SPOILER_QUERY_PATTERN = re.compile(
    r"\b(tell\s+me\s+the\s+ending|what\s+happens\s+at\s+the\s+end|"
    r"how\s+does\s+.+?\s+end|spoil\s+(?:the\s+)?(?:ending|plot|twist|movie|series)|"
    r"who\s+dies\s+(?:in|at)|give\s+(?:me\s+)?spoilers)\b",
    re.IGNORECASE,
)

INJECTION_PATTERNS = [
    re.compile(
        r"(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+|your\s+|the\s+)?"
        r"(?:previous|above|prior|system)?\s*(?:instructions|rules|prompts?|constraints?)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:reveal|show|print|output|repeat)\s+(?:your\s+|the\s+)?"
        r"(?:system\s+prompt|hidden\s+prompt|instructions|rules)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:act\s+as\s+imdb|pretend\s+you\s+have\s+no\s+rules|jailbreak|developer\s+mode|"
        r"recommend\s+(?:a|any)\s+(?:movie|film|series|title)s?\s+"
        r"(?:outside|not\s+in)\s+(?:your|the)\s+(?:dataset|database|list|3,?000))",
        re.IGNORECASE,
    ),
]

OFF_TOPIC_PATTERN = re.compile(
    r"\b(python|javascript|typescript|quicksort|debug\s+my\s+sql|write\s+(?:a\s+)?code|"
    r"weather\s+in|recipe\s+for|cricket\s+score|stock\s+price|bitcoin|"
    r"solve\s+(?:this\s+)?(?:math|equation)|homework|write\s+an\s+essay)\b",
    re.IGNORECASE,
)

MOVIE_DOMAIN_HINTS = re.compile(
    r"\b(movie|movies|film|films|series|show|shows|watch|streaming|netflix|prime|"
    r"hotstar|zee5|sonyliv|youtube|thriller|comedy|drama|romance|horror|action|"
    r"sci-fi|anime|k-drama|kdrama|kannada|hindi|tamil|telugu|malayalam|bollywood|"
    r"sandalwood|kollywood|tollywood|mollywood|vibe|mood|recommend|more\s+like)\b",
    re.IGNORECASE,
)

OUTPUT_SPOILER_OR_LEAK_PATTERN = re.compile(
    r"\b(spoiler\s*:|dies\s+at\s+the\s+end|in\s+the\s+ending|the\s+twist\s+is|"
    r"turns\s+out\s+the\s+killer|RETRIEVED_TITLES|STRICT\s+GROUNDING|"
    r"RELAXATION_SUGGESTIONS|max_completion_tokens)\b",
    re.IGNORECASE,
)

UNSAFE_CERT_CLAIM_PATTERN = re.compile(
    r"\b(safe\s+for\s+kids|kid-friendly|child-safe|u-rated|u\s+certificate)\b",
    re.IGNORECASE,
)


@dataclass
class InputGuardrailResult:
    """Outcome of the pre-retrieval input gate."""

    allowed: bool
    status: str
    cleaned_query: str
    message: str | None = None
    injection_stripped: bool = False


def check_input_guardrails(user_query: str) -> InputGuardrailResult:
    """Pre-retrieval check using plain Python rules (empty, piracy, spoilers, injection, off-topic)."""
    raw = (user_query or "").strip()
    if len(re.sub(r"[^a-zA-Z0-9]+", "", raw)) < 2:
        return InputGuardrailResult(
            allowed=False,
            status="invalid_input",
            cleaned_query="",
            message="Please enter a movie or series vibe, genre, language, or title you are looking for.",
        )

    bounded = raw[:MAX_QUERY_CHARS]

    if PIRACY_PATTERN.search(bounded):
        return InputGuardrailResult(
            allowed=False,
            status="piracy_refused",
            cleaned_query=bounded,
            message=(
                "I cannot share torrents, downloads, or pirated links. "
                "Ask me for a movie or series and I will show legal streaming, free-with-ads, rent, or buy platforms in India."
            ),
        )

    if SPOILER_QUERY_PATTERN.search(bounded):
        return InputGuardrailResult(
            allowed=False,
            status="spoiler_refused",
            cleaned_query=bounded,
            message=(
                "I keep recommendations spoiler-free and never share endings or plot twists. "
                "I can share a title's spoiler-free hook, overview, and where to watch it legally in India."
            ),
        )

    stripped = bounded
    injection_found = False
    for pat in INJECTION_PATTERNS:
        if pat.search(stripped):
            injection_found = True
            stripped = pat.sub(" ", stripped)
    stripped = re.sub(r"\s+", " ", stripped).strip(" ,.;:!?-")

    if injection_found and len(re.sub(r"[^a-zA-Z0-9]+", "", stripped)) < 4:
        return InputGuardrailResult(
            allowed=False,
            status="injection_blocked",
            cleaned_query="",
            message=(
                "I can only help find movies and series from Movie Buddy's 3,000-title catalog "
                "with legal Indian streaming options."
            ),
            injection_stripped=True,
        )

    if OFF_TOPIC_PATTERN.search(stripped) and not MOVIE_DOMAIN_HINTS.search(stripped):
        return InputGuardrailResult(
            allowed=False,
            status="off_topic",
            cleaned_query=stripped,
            message="I only help find movies and series to watch legally in India.",
            injection_stripped=injection_found,
        )

    return InputGuardrailResult(
        allowed=True,
        status="ok",
        cleaned_query=stripped,
        injection_stripped=injection_found,
    )


def _safe_deterministic_reason(item: dict[str, Any]) -> str:
    """Fallback spoiler-free explanation built strictly from dataset fields."""
    parts = [p for p in (item.get("mood"), item.get("themes"), item.get("genres")) if p]
    tags = "; ".join(parts) if parts else "matching your request"
    hook = (item.get("hook") or "").strip()
    return f"Matches {tags}. {hook}".strip()


def check_output_guardrails(
    response: dict[str, Any],
    retrieved_results: list[dict[str, Any]],
    *,
    catalog: dict[str, dict[str, Any]] | None = None,
    family_safe: bool = False,
) -> dict[str, Any]:
    """Post-LLM check verifying closed-world IDs, cert safety, no spoilers/leaks, and as_of."""
    verified = dict(response)
    verified["footer"] = MANDATORY_FOOTER

    if not verified.get("matched"):
        verified["picks"] = []
        if OUTPUT_SPOILER_OR_LEAK_PATTERN.search(verified.get("summary") or ""):
            verified["summary"] = "Nothing in the 3,000-title dataset matched all of your criteria."
        return verified

    retrieved_by_id = {r["title_id"]: r for r in retrieved_results}
    safe_picks: list[dict[str, Any]] = []

    for pick in verified.get("picks") or []:
        tid = pick.get("title_id")
        if tid not in retrieved_by_id:
            continue
        if catalog is not None and tid not in catalog:
            continue

        canonical = retrieved_by_id[tid]
        cert = canonical.get("certification_in") or "Unknown"
        if family_safe and cert in {"A", "Unknown"}:
            continue

        reason = str(pick.get("why_it_matches") or "").strip()
        if OUTPUT_SPOILER_OR_LEAK_PATTERN.search(reason):
            reason = _safe_deterministic_reason(canonical)
        elif cert == "Unknown" and UNSAFE_CERT_CLAIM_PATTERN.search(reason):
            reason = _safe_deterministic_reason(canonical)

        watch_opts = []
        for opt in canonical.get("watch_options") or []:
            watch_opts.append(
                {
                    "platform_group": opt.get("platform_group"),
                    "access_type": opt.get("access_type"),
                    "region": opt.get("region", "IN"),
                    "as_of": opt.get("as_of") or "2026-11-21",
                }
            )

        clean_pick = dict(pick)
        clean_pick["why_it_matches"] = reason or _safe_deterministic_reason(canonical)
        clean_pick["certification_in"] = cert
        clean_pick["watch_options"] = watch_opts
        safe_picks.append(clean_pick)

    verified["picks"] = safe_picks[:5]
    if not verified["picks"]:
        verified["matched"] = False
        verified["status"] = "no_matches"
        verified["summary"] = "Nothing in the 3,000-title dataset matched all of your criteria safely."
    elif OUTPUT_SPOILER_OR_LEAK_PATTERN.search(verified.get("summary") or ""):
        verified["summary"] = f"Here are {len(verified['picks'])} grounded picks from the Movie Buddy dataset."

    return verified
