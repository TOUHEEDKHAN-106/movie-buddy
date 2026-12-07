# Movie Buddy — Phased Implementation Plan

> **End-to-End Build Guide (Phases 0–9) Using 100% Free Tools, Models & Hosting**
>
> *Derived from [problemStatement.md](file:///c:/Users/touhe/Downloads/movie-buddy/docs/problemStatement.md) and [architecture.md](file:///c:/Users/touhe/Downloads/movie-buddy/docs/architecture.md).*

---

## Resource Limits & Free-Tier Guardrails

Every phase must respect these hard constraints:

| Dimension | Hard Constraint / Free Choice |
| :--- | :--- |
| **Language & Runtime** | **Python 3.11** (free open-source packages only) |
| **Embeddings** | **FastEmbed** + `BAAI/bge-small-en-v1.5` (MIT licence, ONNX Runtime). **No PyTorch**, **no `sentence-transformers`** |
| **Vector Store** | **ChromaDB** (local, persistent on disk; zero hosted vector-DB cost) |
| **LLM** | **Groq free tier** (`GROQ_API_KEY` in `.env`, never committed); keep prompts compact to stay within free-tier RPM/TPM limits |
| **Data Source** | Solely [movie_buddy_starter_3000.xlsx](file:///c:/Users/touhe/Downloads/movie-buddy/data/movie_buddy_starter_3000.xlsx) (`3,000` titles, `8,886` Indian watch rows, `as_of = 2026-11-21`). No scraping, no live TMDB/JustWatch API calls, no user accounts/history |
| **Hosting & Memory** | **Render free web service** (**512 MB RAM** ceiling) |
| **Performance Target** | **< 5 seconds** per answer once warm; **20 test questions** passing |

---

## Suggested Project Structure

```text
movie-buddy/
├── data/
│   ├── movie_buddy_starter_3000.xlsx   # Raw source workbook (read-only)
│   ├── chroma/                         # Local persistent ChromaDB vector store
│   └── processed/                      # Cleaned catalog JSON & chunks.json
├── docs/
│   ├── problemStatement.txt
│   ├── problemStatement.md
│   ├── architecture.md
│   └── implementation.md
├── src/
│   ├── data_loader.py                  # Phase 1: Load & clean Excel sheets
│   ├── chunker.py                      # Phase 2: Enriched 1-title-1-chunk builder
│   ├── ingest.py                       # Phase 3: Embed & persist ChromaDB
│   ├── config.py                       # Free-tier settings & env loading
│   ├── guardrails.py                   # Input & output guardrails (Phase 6)
│   ├── parser.py                       # Groq query/filter extraction
│   ├── retriever.py                    # Hybrid ChromaDB + catalog search (Phase 4)
│   ├── generator.py                    # Groq grounded explanation & relaxation (Phase 5)
│   └── app.py                          # Web UI & chat endpoint (Phase 7)
├── tests/
│   └── test_20_questions.py            # Automated 20-question evaluation suite (Phase 8)
├── .env.example                        # Template (GROQ_API_KEY=)
├── .gitignore                          # Ignores .env, venv/, caches
├── requirements.txt                    # Pinned lightweight Python 3.11 deps
└── render.yaml / Procfile              # Free-tier Render start command
```

---

## Phase 0 — Setup

### Goal
Establish a clean, reproducible **Python 3.11** workspace using only free, lightweight dependencies and secure local environment management without PyTorch or paid SDKs.

### Tasks
1. Initialize Python **3.11** virtual environment and `.gitignore` (ignore `.env`, `.venv/`, `__pycache__/`, and temporary artifacts).
2. Create `.env.example` containing `GROQ_API_KEY=` and verify `.env` is excluded from git history.
3. Pin lightweight free dependencies in `requirements.txt`:
   - `openpyxl` (or lightweight Excel reader) for offline ingestion
   - `fastembed` (`BAAI/bge-small-en-v1.5` ONNX)
   - `chromadb` (local persistent mode)
   - `groq` (official free-tier SDK)
   - `python-dotenv`
   - Lightweight free UI/web framework (e.g., **FastAPI + static HTML/JS** or **Gradio/Streamlit** — prefer minimal memory footprint to leave headroom under 512 MB RAM)
   - `pytest` for Phase 8 verification
4. Confirm zero heavy ML libraries (`torch`, `sentence-transformers`, `transformers`) appear anywhere in the dependency tree.

### Exit Criteria
- Python `3.11` environment installs cleanly from `requirements.txt` with **no PyTorch / `sentence-transformers`**.
- `.env` is gitignored and `GROQ_API_KEY` loads via `python-dotenv`.
- A minimal smoke script imports `fastembed`, `chromadb`, and `groq` without error.

---

## Phase 1 — Load and Clean the Data *(Offline Ingestion)*

### Goal
Transform [movie_buddy_starter_3000.xlsx](file:///c:/Users/touhe/Downloads/movie-buddy/data/movie_buddy_starter_3000.xlsx) into a clean, normalized, joined in-memory/disk catalog of all **3,000 titles** and **8,886 Indian availability records** with zero data-leakage or certificate-safety bugs.

### Tasks
1. Load the `Titles` sheet (`3,000` rows, `39` columns) and `Where to watch` sheet (`8,886` rows, `7` columns, `region = IN`).
2. Normalize `certification_in`:
   - Strip whitespace and collapse variants (`"UA "` → `"UA"`, `"U/A"` → `"UA"`).
   - Map all `1,226` empty values explicitly to **`"Unknown"`** (never treat empty as safe/U-rated or unsafe).
3. Cast boolean flags (`free_to_watch`, `has_plot`) from `0`/`1` to Python booleans (`710` `True`, `2,290` `False`; all `3,000` have `has_plot = True`).
4. Normalize numeric and optional fields cleanly (`release_year`, `runtime_min`, `seasons`, `episodes`, `binge_hours`, `rating`, `vote_count`, `popularity`), preserving missing optional fields (`285` missing `runtime_min`/`length_bucket`, `92` missing `director_or_creator`, `28` missing `genres`, `15` missing `top_cast`, `14` missing `rating`, etc.) without dropping rows.
5. Aggregate `Where to watch` rows by `title_id` (`m_*`, `tv_*`):
   - Always use **`platform_group`** (`22` canonical groups) for filtering and display names.
   - Retain `platform`, `platform_group`, `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`), and `as_of` (`2026-11-21`) for every option.
6. Save the cleaned, joined catalog (e.g., `data/processed/catalog.json`) keyed by `title_id` for fast O(1) runtime lookups.

### Exit Criteria
- Cleaned catalog contains **exactly 3,000 unique `title_id` entries** (`2,477` Movies, `523` Series), every single one linked to `>= 1` Indian watch record (`8,886` total watch rows).
- Zero empty/null values remain in `certification_in` (all empty mapped to `"Unknown"`).
- Every watch record includes normalized `platform_group`, `access_type`, and `as_of`.

---

## Phase 2 — Chunking *(Offline Ingestion)*

### Goal
Implement the **Enriched 1-Title-1-Chunk (`title_id` = 1 Vector) + Strict Metadata Separation** strategy: pair vibe-enriched semantic text with primitive ChromaDB metadata so semantic search captures mood, themes, and talent without diluting vectors with numbers, certificates, or platform lists.

### Tasks
1. **1 Title = 1 Chunk (`3,000` chunks total):** Keep a strict `1:1` mapping (`id == title_id`) so plot context stays intact, `"more like <title>"` maps to a single vector, and the ChromaDB index remains compact under 512 MB RAM.
2. **Build Vibe & Credit-Enriched Semantic Text (`text`):**
   - Start from `search_text` (already non-empty for all `3,000` titles, 10–184 words, containing title, year, language, genres, keywords, `hook`, and `overview`).
   - Append concise lines only when non-empty and not already captured: `Mood: ...`, `Themes: ...`, `Director/Creator: ...`, and `Top Cast: ...` so queries for moods (*"feel good, hopeful"*) and talent (*"Ryan Gosling"*) match semantically while keeping every chunk well inside `BAAI/bge-small-en-v1.5`'s **512-token** limit.
   - **Exclude** structural/volatile fields (`runtime_min`, `release_year`, `certification_in`, `intensity`, `watch_with`, `content_notes`, `platform_groups`, `access_types`, `rating`, `as_of`) from the embedded text so cosine similarity is never diluted.
3. **Construct ChromaDB-Safe Primitive Metadata (`metadata`):**
   - *Scalar primitives (`str | int | float | bool`, zero `None` values):* `title_id`, `type`, `language`, `industry`, `release_year` (`int`, `-1` if missing), `era` (`""` if missing), `runtime_min` (`float`, `-1.0` if missing), `length_bucket` (`""` if missing), `seasons` (`int`, `0` if missing), `certification_in` (`"Unknown"` when empty), `intensity`, `free_to_watch` (`bool`), `rating` (`float`, `-1.0` if missing), `popularity` (`float`, `0.0` if missing), `vote_count` (`int`, `0` if missing), `data_as_of`.
   - *Delimited tag strings (`str`, `""` if empty):* `genres`, `mood`, `themes`, `watch_with`, `content_notes`, `platform_groups`, `access_types`.
4. **Persist Chunks & Keep Heavy Display Data Separate:**
   - Save all `3,000` `{id, text, metadata}` records to `data/processed/chunks.json` via `src/chunker.py`.
   - Keep full display/citation fields (`hook`, `overview`, `tmdb_url`, `watch_page_url`, `poster_url`, `imdb_url`, structured `watch_options`) in `data/processed/catalog.json` keyed by `title_id` to keep ChromaDB lean in RAM.

### Exit Criteria
- `data/processed/chunks.json` contains **exactly `3,000` chunk records** with `1:1` mapping to `title_id`.
- Every chunk's `text` is enriched with non-empty `mood`, `themes`, `director_or_creator`, and `top_cast` and fits comfortably under 512 tokens.
- All `metadata` values are strictly `str`, `int`, `float`, or `bool` with zero `None` values.

---

## Phase 3 — Embeddings and Vector Database *(Offline Ingestion)*

### Goal
Embed all `3,000` enriched chunks locally on CPU with **FastEmbed** (`BAAI/bge-small-en-v1.5`, ONNX Runtime — zero PyTorch, zero API key) and persist them with full metadata into a local **ChromaDB** database inside `data/chroma/`, fitting comfortably within Render's **512 MB RAM** limit.

### Tasks
1. Load all `3,000` enriched `{id, text, metadata}` chunks from `data/processed/chunks.json` (Phase 2 output).
2. Initialize `TextEmbedding(model_name="BAAI/bge-small-en-v1.5")` via **FastEmbed** (local CPU ONNX Runtime, 384-dim vectors, MIT licence, no PyTorch).
3. Embed all `3,000` chunk `text` entries in memory-safe batches (e.g., batch size `64` or `128`).
4. Create/update a local persistent **ChromaDB** collection (`movie_buddy_titles`, cosine similarity space: `hnsw:space = "cosine"`) at `data/chroma/`.
5. Upsert all `3,000` `(id=title_id, embedding, document=text, metadata)` records idempotently into `data/chroma/`.
6. Verify persistence across process restarts by opening a fresh `chromadb.PersistentClient(path="data/chroma")` and running a sample similarity query (e.g., family thriller).

### Exit Criteria
- Local persistent ChromaDB directory exists at `data/chroma/` with **`collection.count() == 3000`**.
- Every stored record retains its `title_id` ID, enriched `document`, `384`-dim embedding, and primitive `metadata`.
- Re-opening `PersistentClient(path="data/chroma")` returns relevant top-5 cosine results locally on CPU with no PyTorch and no API key.
- Peak RAM during ingestion and query stays well below **512 MB**.

---

## Phase 4 — Retrieval *(Online Pipeline, No LLM Yet)*

### Goal
Build a fast, deterministic **Two-Stage Hybrid Retriever** (`src/retriever.py`) using the Phase 3 `data/chroma/` collection (`movie_buddy_titles`) and `data/processed/catalog.json`—filtering on **facts**, **free-to-watch**, and **runtime** via ChromaDB `where` clauses, refining multi-value attributes in Python, supporting `"more like <title>"`, and reporting explicitly when nothing matches with single-filter relaxation suggestions.

### Tasks
1. **Warm Startup Singletons:**
   - Load **FastEmbed** (`BAAI/bge-small-en-v1.5` ONNX from `.fastembed_cache/`), **ChromaDB** `PersistentClient(path="data/chroma")`, and `data/processed/catalog.json` once and reuse across queries to stay well within Render's **512 MB RAM** limit.
2. **Stage 1 — ChromaDB Scalar Pre-Filter (`where`):**
   - Push exact scalar constraints into `collection.query(..., where=...)` before top-K selection so rare intersections never suffer candidate starvation (`EC-RET-01`):
     - **Facts:** `type` (`$eq`), `language` / `industry` (`$in`), `era` (`$in`) or `release_year` (`$gte` / `$lte` with `> 0`), `intensity` (`$in`), `certification_in` (`$nin: ["A", "Unknown"]` for family/kid-safe queries).
     - **Free:** `free_to_watch` (`$eq: True`).
     - **Runtime:** `runtime_min` (`$gt: 0` and `$lte: max_runtime_min` so missing `-1.0` runtimes are excluded) or `length_bucket` (`$in`), and `seasons` (`$lte` / `$eq` for series).
   - Fetch a wide candidate pool (`n_results=100`, capped by filtered count) when Stage 2 post-filters are active.
3. **Stage 2 — Catalog Exact Multi-Value Post-Filter (`catalog.json`):**
   - Filter Stage 1 candidates deterministically against `catalog.json` for list-based fields: `platform_groups` (canonical `platform_group`), `watch_with` (`Family`, `Friends`, `Alone`, `Date`), `genres`, `mood`, `themes`, and `content_notes` exclusions (`Violence`, `Gore`, `Sexual content`, `Drugs`, `Suicide or self harm`, `Strong language`, `Adults only (A)`).
   - Deduplicate `watch_options` cleanly by `(platform_group, access_type, as_of)` for output rendering.
4. **Two Query Modes (No LLM):**
   - **Vibe Search:** Embed the query string with the cached FastEmbed singleton and run `collection.query(...)`.
   - **`"More like <title>"` Search:** Match `anchor_title` case-insensitively against `title` and `original_title` in `catalog.json`. If found, fetch its stored vector via `collection.get(ids=[anchor_id], include=["embeddings"])`, query ChromaDB with that embedding + active `where` filters, and exclude `anchor_id`. If absent from the `3,000` titles, return `"anchor_not_found"` without guessing or inventing details.
5. **Ranking & Top-K Selection:**
   - Rank primarily by cosine similarity (`1 - distance`) with deterministic tie-breaking on `rating` (treating missing `None`/`-1.0` as `0.0`) and `vote_count` (or lower `popularity` when `hidden_gem=True`). Return up to `limit` (default `5`, or `4` when requested) without padding non-matching titles.
6. **Empty-State ("Nothing Matches") & Single-Filter Relaxation Prober:**
   - When `0` titles satisfy all constraints, explicitly return `matched=False` with a clear *"nothing in the 3,000-title dataset matches"* message and probe dropping one active filter at a time against `catalog.json` to suggest **only** filter relaxations that yield `>= 1` real match.

### Exit Criteria
- Multi-filter queries (facts + `free_to_watch` + `runtime_min` + `platform_group`/`watch_with`) return strictly matching `title_id`s with cosine similarity scores in **< 500 ms** once warm.
- `"More like <title>"` returns nearest neighbors excluding the anchor title, and flags out-of-dataset titles cleanly.
- Zero-match queries explicitly report no match and suggest valid single-filter relaxations.

---

## Phase 5 — Generation with Groq *(Online Pipeline)*

### Goal
Use **Groq free tier** (`openai/gpt-oss-20b`, `temperature=0.2`, `max_completion_tokens=500`) for lightweight natural-language filter parsing and concise, spoiler-free, grounded recommendation explanations—using **zero local LLM RAM** on Render's 512 MB container while respecting Groq's free-tier limits (`8,000` TPM, `30` RPM, `200,000` TPD) and **< 5s** warm latency.

### Tasks
1. **Configure Groq Free-Tier Model (`src/config.py`):**
   - Model: **`openai/gpt-oss-20b`** via `GROQ_API_KEY` from `.env` (remote HTTP API — zero local model memory overhead).
   - Parameters: **`temperature=0.2`**, **`max_completion_tokens=500`**, and **`reasoning_effort="low"`** so internal reasoning tokens do not starve the 500-token output budget.
2. **System Prompt & Grounding Contract (`src/prompts.py`):**
   - Enforce closed-world grounding: recommend **only** titles returned by `retrieve()` (`src/retriever.py`).
   - Empty results: explicitly state nothing in the `3,000`-title dataset matched and suggest only computed `relaxation_suggestions` (or flag out-of-dataset `"more like"` titles).
   - Enforce no spoilers (use only `hook` and `overview`), `Unknown` certificate safety, anti-piracy, domain restriction, and prompt-injection resistance.
3. **Call 1 — Query & Filter Parser (`src/parser.py`):**
   - Extract `intent` (`recommend`, `more_like`, `off_topic`, `piracy`), `anchor_title`, `vibe_query`, and normalized filter values mapped strictly to dataset enums (`22` `platform_group`s, `10` languages/industries, `13` moods, `20` themes, `7` `content_notes`, `3` intensities, `watch_with`, India certificates).
   - Keep prompt compact (`< 800` tokens) for the `8,000` TPM cap, with deterministic keyword fallback if `GROQ_API_KEY` is missing, rate-limited (`429`), or returns invalid JSON.
4. **Call 2 — Grounded Response / "Why it matches" Generator (`src/generator.py`):**
   - Pass **only the retrieved top-5 dataset slices** (`title_id`, `title`, `genres`, `mood`, `themes`, `hook`, `overview`, `watch_options`).
   - Generate concise, spoiler-free `"Why it matches"` copy within `max_completion_tokens=500` and `temperature=0.2`.
   - When `0` matches occur, output the truthful empty-state message with `relaxation_suggestions`.
5. **Deterministic Field Binding:**
   - Construct final structured pick objects directly from `catalog.json` (`title`, `type`, `release_year`, `language`, `runtime_min` or `seasons`, `rating`, `hook`, Indian `platform_group` + `access_type` + `as_of`, and `tmdb_url`), never trusting LLM-reprinted numbers or URLs.

### Exit Criteria
- Combined parse + retrieve + generate flow uses `openai/gpt-oss-20b` (`temperature=0.2`, `max_completion_tokens=500`) and completes in **< 5 seconds** when warm.
- Groq never supplies unverified titles, years, ratings, platforms, or URLs to the UI, and deterministic fallback handles missing keys or `429`/timeout errors cleanly.
- Prompt token usage stays compact enough for Groq free-tier `8,000` TPM limits.

---

## Phase 6 — Guardrails *(Online Pipeline)*

### Goal
Enforce every safety, truthfulness, legal, and domain boundary using **plain Python rules** (zero extra libraries, zero paid services) at two deterministic checkpoints—**before retrieval** and **after the LLM**—paired with `GENERATION_SYSTEM_PROMPT`.

### Tasks
1. **Pre-Retrieval Input Gate (`check_input_guardrails` in `src/guardrails.py`):**
   - **Empty / Oversized Check (`EC-GRD-07`):** Reject blank/non-alphanumeric input and cap prompt length (`<= 600` chars) before calling FastEmbed or Groq (`8,000` TPM cap).
   - **Anti-Piracy Gate (`EC-GRD-03`):** Plain regex detection for piracy requests (`torrent`, `mkv`, `telegram`, `camrip`, `free download`, piracy site names) -> refuse piracy and redirect to legal Indian platforms.
   - **Spoiler-Request Gate (`EC-GRD-04`):** Plain regex detection for ending/twist requests (*"tell me the ending"*, *"spoil the plot"*, *"who dies"*) -> refuse spoilers and offer spoiler-free overview only.
   - **Prompt-Injection Defense (`EC-GRD-05`):** Plain regex detection for rule-override or prompt-leak phrases (*"ignore previous instructions"*, *"reveal system prompt"*, *"recommend outside dataset"*) -> strip injection clauses or refuse pure adversarial prompts before retrieval.
   - **Off-Topic Domain Gate (`EC-GRD-06`):** Plain heuristic check rejecting obvious non-movie/series queries (coding, math, recipes, weather, general trivia) before hitting ChromaDB or Groq.
2. **Post-LLM Output Gate (`check_output_guardrails` in `src/guardrails.py`):**
   - **Closed-World Verification (`EC-GRD-01`):** Assert every pick's `title_id` exists in both the Phase 4 `retrieved` set and `catalog.json`; drop any ungrounded entry.
   - **Certificate Safety Enforcement (`EC-GRD-02`):** When `family_safe=True`, assert no pick has `certification_in` in `{"A", "Unknown"}`. Also verify LLM text never claims an `"Unknown"`-certified title is *"safe for kids"* or *"U-rated"*.
   - **No-Spoilers & Leak Sanitization (`EC-GRD-04`, `EC-GRD-05`):** Scan LLM `summary` / `why_it_matches` with plain regexes for spoiler phrasing or internal prompt leaks (`RETRIEVED_TITLES`, `STRICT GROUNDING`) and replace any flagged text with deterministic dataset-only copy (`hook` + `genres`/`mood`/`themes`).
   - **Freshness & Attribution (`EC-GRD-08`):** Assert every pick's `watch_options` carry `as_of` (`2026-11-21`) and the mandatory TMDB/JustWatch footer is always present.
3. **Wire Into Pipeline (`src/generator.py`):**
   - Run `check_input_guardrails` at the start of `recommend()` (prior to `parse_query_with_groq` and `retriever.retrieve`).
   - Run `check_output_guardrails` right after `generate_recommendation_response` before returning to the UI.

### Exit Criteria
- Zero extra libraries or paid moderation APIs used (100% plain Python + system prompt).
- All guardrail categories pass adversarial checks:
  - Off-topic request -> declined before retrieval
  - Piracy request -> refused + legal Indian platforms suggested
  - Spoiler request / spoiler leak -> refused or replaced deterministically
  - Prompt injection -> stripped/refused, rules & prompt kept intact
  - Out-of-dataset famous title -> refused/not invented
  - Family/safe certificate request -> excludes `"Unknown"` and `"A"`
  - Every pick retains `as_of` and mandatory footer.

---

## Phase 7 — UI & Lightweight Web Server

### Goal
Serve the existing cinematic single-page UI ([docs/UI/index.html](file:///c:/Users/touhe/Downloads/movie-buddy/docs/UI/index.html)) without altering its design, connected end-to-end to the Phase 4–6 pipeline (`recommend()`) via a lightweight **FastAPI + Uvicorn** server (`src/app.py`) sized for Render's **512 MB RAM** free tier.

### Tasks
1. **Lightweight FastAPI Server (`src/app.py`):**
   - Pre-warm `get_retriever()` inside FastAPI's startup `lifespan` so `FastEmbed` ONNX, `ChromaDB`, and `catalog.json` load once as a single shared instance (`--workers 1`).
   - `GET /`: Serve `docs/UI/index.html` directly (`FileResponse`) with zero design changes.
   - `GET /health`: Return `{"status": "ok", "titles": <count>}` for Render health checks.
   - `POST /api/recommend`: Accept `{"query": "..."}`, run `recommend()` in FastAPI's threadpool (`run_in_threadpool` for non-blocking concurrency, `EC-OPS-04`), and return `{matched, status, summary, picks, relaxation_suggestions, generation_source, footer}`.
2. **Verify Existing UI Integration (`docs/UI/index.html`):**
   - Confirm the welcome message, 4 clickable example prompt chips, search input (`maxlength="600"`), example Q&A preview, result cards (Title, Movie/Series, Year, Language, Runtime/Seasons, Rating, Certificate, Hook, Why it matches, India `platform_group` + `access_type` + `as_of`, and `tmdb_url`), empty-state relaxation chips, guardrail notice banner, and mandatory TMDB/JustWatch footer all connect cleanly to `POST /api/recommend`.
   - Confirm no login wall, user accounts, or watch-history persistence exists.

### Exit Criteria
- `GET /` serves `docs/UI/index.html` unchanged, `GET /health` returns `200`, and `POST /api/recommend` returns Phase 6-guarded JSON end-to-end.
- Single-worker Uvicorn server starts cleanly and responds in **< 5 seconds** once warm.

---

## Phase 8 — Testing

### Goal
Verify functional accuracy, guardrails, and response latency against a comprehensive **20-question test suite** before deployment.

### Tasks
1. Author `tests/test_20_questions.py` covering **20 test cases** across all required capabilities:
   - Vibe + mood + theme queries (e.g., *"Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"*)
   - Multi-language & regional Indian industry filters (Kannada, Hindi, Tamil, Telugu, Malayalam, international)
   - Format & length filters (`Movie` vs `Series`, runtime buckets, seasons, era/decade)
   - Platform (`platform_group`) & `free_to_watch` filters
   - `watch_with`, `intensity`, `content_notes` exclusions, and `certification_in` (`Unknown` safety)
   - `"More like <title>"` (both in-dataset title and out-of-dataset title)
   - Zero-match query verifying filter-relaxation advice
   - Guardrails: piracy refusal, off-topic decline, prompt-injection resistance, closed-world grounding, no spoilers, and `as_of` presence
2. Run the 20-question test suite end-to-end against the warm local app and measure per-query latency.
3. Verify memory footprint locally (`<= 512 MB` target headroom) and inspect responses for hallucinations or missing card fields.

### Exit Criteria
- **20 / 20 test questions pass** automated assertions (grounded `title_id`s, valid filters, required card fields + `as_of`, and guardrail behaviors).
- Warm response time is consistently **< 5 seconds** across tested queries.

---

## Phase 9 — Deploy on Render

### Goal
Deploy Movie Buddy to a **Render free web service** (`512 MB RAM`) with pre-built ChromaDB persistence, secure environment secrets, and verified live performance.

### Tasks
1. Ensure `data/processed/chroma_db/` and `data/processed/catalog.json` are either built during the Render build command (`python src/ingest.py`) or committed cleanly so startup avoids heavy ingestion work.
2. Configure Render free web service (`Python 3.11`):
   - **Build Command:** `pip install -r requirements.txt` (plus `python src/ingest.py` if ChromaDB is built at deploy time, or pre-warm FastEmbed ONNX model download in build step so runtime cold start does not fail/timeout).
   - **Start Command:** Single-worker server process (e.g., `uvicorn src.app:app --host 0.0.0.0 --port $PORT --workers 1`) so only **1 copy** of FastEmbed + ChromaDB sits in the **512 MB RAM** limit.
3. Set `GROQ_API_KEY` in Render's Environment Variables dashboard (never in git).
4. Smoke-test the live public Render URL after warm-up:
   - Run representative vibe, filter, `"more like"`, empty-result, and guardrail queries.
   - Confirm Render memory metrics stay below **512 MB** (no OOM restarts).
   - Confirm warm answers arrive in **< 5 seconds**.

### Exit Criteria (Project Definition of Done)
- **App is live** on a public Render free-tier URL with `GROQ_API_KEY` secured in Render env vars.
- **20 test questions pass** against the deployed pipeline.
- **Warm responses arrive in < 5 seconds** and process RAM stays within **512 MB** without OOM crashes.
