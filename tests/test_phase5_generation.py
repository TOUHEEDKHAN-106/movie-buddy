"""Phase 5 tests: verify Groq gpt-oss-20b config, system prompt, closed-world binding, and fallbacks."""

import json
from types import SimpleNamespace

from src.config import GROQ_MAX_TOKENS, GROQ_MODEL, GROQ_TEMPERATURE
from src.generator import recommend
from src.prompts import GENERATION_SYSTEM_PROMPT


class _FakeCompletions:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        messages = kwargs["messages"]
        user_msg = messages[-1]["content"]

        # Call 1: parser
        if "Extract Movie Buddy search filters" in messages[0]["content"]:
            payload = {
                "intent": "recommend",
                "anchor_title": None,
                "vibe_query": "light heartwarming friendship",
                "type": "Movie",
                "languages": ["Kannada", "Hindi"],
                "max_runtime_min": 120,
                "free_to_watch": True,
                "intensities": ["Light"],
            }
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))]
            )

        # Call 2: generator (intentionally inject a fake outside ID to test closed-world guardrail)
        ctx = json.loads(user_msg)["RETRIEVED_TITLES"]
        reasons = {item["title_id"]: f"Great {item['language']} pick matching your light vibe." for item in ctx}
        reasons["m_99999999"] = "Hallucinated outside movie that must be ignored."
        gen_payload = {"summary": "Here are grounded dataset picks for you.", "reasons": reasons}
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(gen_payload)))]
        )


class _FakeGroqClient:
    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=_FakeCompletions())


def test_groq_model_params_and_system_prompt() -> None:
    assert GROQ_MODEL == "openai/gpt-oss-20b"
    assert GROQ_TEMPERATURE == 0.2
    assert GROQ_MAX_TOKENS == 500
    assert "RETRIEVED_TITLES" in GENERATION_SYSTEM_PROMPT
    assert "retrieve()" in GENERATION_SYSTEM_PROMPT
    assert "openai/gpt-oss-20b" in GENERATION_SYSTEM_PROMPT
    assert "temperature=0.2" in GENERATION_SYSTEM_PROMPT
    assert "max_completion_tokens=500" in GENERATION_SYSTEM_PROMPT


def test_recommend_uses_gpt_oss_20b_params_and_enforces_closed_world() -> None:
    fake = _FakeGroqClient()
    out = recommend(
        "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch",
        client=fake,
        limit=4,
    )
    assert out["matched"] is True
    assert out["generation_source"] == "groq"
    assert 1 <= len(out["picks"]) <= 4
    assert all(p["title_id"] != "m_99999999" for p in out["picks"])

    # Verify Groq call arguments on both parser and generator calls
    assert len(fake.chat.completions.calls) == 2
    for call in fake.chat.completions.calls:
        assert call["model"] == "openai/gpt-oss-20b"
        assert call["temperature"] == 0.2
        assert call["max_completion_tokens"] == 500


def test_empty_match_scenario_returns_relaxation_without_hallucinating() -> None:
    out = recommend("Kannada movie from the 1930s free to watch", client=None, limit=4)
    assert out["matched"] is False
    assert out["status"] == "no_matches"
    assert out["picks"] == []
    assert "Nothing in the 3,000-title dataset matches" in out["summary"]
    assert len(out["relaxation_suggestions"]) >= 1
