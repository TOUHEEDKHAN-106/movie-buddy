"""Phase 7: Lightweight FastAPI web server connecting docs/UI/index.html to Movie Buddy."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from src.config import MAX_RESULTS, ROOT_DIR
from src.generator import recommend
from src.retriever import get_retriever

UI_HTML_PATH = ROOT_DIR / "docs" / "UI" / "index.html"


class RecommendRequest(BaseModel):
    """Request body for POST /api/recommend."""

    query: str = Field(default="", max_length=1000)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Pre-warm FastEmbed, ChromaDB, and catalog.json once at startup."""
    get_retriever()
    yield


app = FastAPI(
    title="Movie Buddy",
    description="Vibe-based movie and series finder for India",
    lifespan=lifespan,
)


@app.get("/", include_in_schema=False)
async def serve_ui() -> FileResponse:
    """Serve the single-page UI directly without altering its design."""
    return FileResponse(UI_HTML_PATH, media_type="text/html; charset=utf-8")


@app.get("/health")
async def health() -> dict[str, Any]:
    """Health check endpoint for Render."""
    retriever = get_retriever()
    return {
        "status": "ok",
        "titles": len(retriever.catalog),
    }


@app.post("/api/recommend")
async def api_recommend(payload: RecommendRequest) -> dict[str, Any]:
    """Run guarded Phase 4-6 recommendation pipeline in worker threadpool."""
    return await run_in_threadpool(recommend, payload.query, None, MAX_RESULTS)
