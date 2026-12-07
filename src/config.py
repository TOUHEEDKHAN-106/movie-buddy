"""Runtime configuration for Movie Buddy (free-tier Groq + local ONNX/ChromaDB)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT_DIR / ".env"

load_dotenv(ENV_PATH, override=False)

GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
GROQ_TEMPERATURE = float(os.getenv("GROQ_TEMPERATURE", "0.2"))
GROQ_MAX_TOKENS = int(os.getenv("GROQ_MAX_TOKENS", "500"))
GROQ_REASONING_EFFORT = os.getenv("GROQ_REASONING_EFFORT", "low")
GROQ_TIMEOUT_SECONDS = float(os.getenv("GROQ_TIMEOUT_SECONDS", "3.5"))

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION", "movie_buddy_titles")
CHROMA_DIR = ROOT_DIR / os.getenv("CHROMA_DIR", "data/chroma")
CATALOG_PATH = ROOT_DIR / os.getenv("CATALOG_PATH", "data/processed/catalog.json")
FASTEMBED_CACHE_DIR = ROOT_DIR / os.getenv("FASTEMBED_CACHE_DIR", ".fastembed_cache")

MAX_RESULTS = int(os.getenv("MAX_RESULTS", "5"))
SESSION_TTL_MINUTES = int(os.getenv("SESSION_TTL_MINUTES", "30"))
MAX_HISTORY_TURNS = int(os.getenv("MAX_HISTORY_TURNS", "4"))

MANDATORY_FOOTER = (
    "This product uses the TMDB API but is not endorsed or certified by TMDB. "
    "Streaming availability by JustWatch."
)


def get_groq_api_key() -> str:
    """Load GROQ_API_KEY from .env / environment without caching stale blanks."""
    load_dotenv(ENV_PATH, override=False)
    return os.getenv("GROQ_API_KEY", "").strip()
