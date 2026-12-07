# Movie Buddy — System Architecture

> **Split into Offline Ingestion and Online Retrieval**
>
> *Derived from [problemStatement.md](file:///c:/Users/touhe/Downloads/movie-buddy/docs/problemStatement.md).*

---

## 1. Architectural Overview

**Movie Buddy** is a closed-world Retrieval-Augmented Generation (RAG) application running on **Python 3.11** using **100% free tools** and hosted on a **Render free web service (512 MB RAM ceiling)**.

To stay well within the **512 MB RAM** limit and meet the **< 5 seconds warm response** target, the system is split into two distinct pipelines:

1. **Offline Ingestion Pipeline (Build / Data-Prep Time):** Parses, cleans, normalizes, and joins [movie_buddy_starter_3000.xlsx](file:///c:/Users/touhe/Downloads/movie-buddy/data/movie_buddy_starter_3000.xlsx) (`3,000` titles and `8,886` Indian streaming rows), builds one unified document per title, computes ONNX embeddings with **FastEmbed** (`BAAI/bge-small-en-v1.5`), and persists vectors and structured metadata into local **ChromaDB** (plus a fast local metadata/availability lookup store if needed).
2. **Online Retrieval & Generation Pipeline (Runtime):** Loads the lightweight ONNX embedder and persistent **ChromaDB** index once at startup, applies pre-retrieval guardrails, extracts structured filters + vibe queries via **Groq free tier**, runs hybrid semantic + metadata retrieval, enforces closed-world and anti-spoiler guardrails, and renders up to **5 grounded recommendation cards** in the UI.

```mermaid
flowchart LR
    subgraph OFFLINE["Offline Ingestion Pipeline - Build Time"]
        XLSX["Excel Workbook<br/>3,000 Titles & 8,886 Watch Rows"] --> CLEAN["Clean, Normalize & Join<br/>on title_id & platform_group"]
        CLEAN --> DOCS["Build 3,000 Title Documents<br/>search_text + Filter Metadata"]
        DOCS --> EMB_OFF["FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5"]
        EMB_OFF --> CHROMA_DISK["Local Persistent ChromaDB<br/>+ Availability Lookup"]
    end

    subgraph ONLINE["Online Retrieval Pipeline - Runtime on Render 512 MB"]
        USER["User Query<br/>Natural Language Vibe + Filters"] --> GUARD_IN["Input Guardrails<br/>Domain, Anti-Piracy & Injection"]
        GUARD_IN --> PARSE["Query Parser - Groq Free Tier<br/>Extract Filters, Vibe & More-Like"]
        PARSE --> EMB_ON["FastEmbed ONNX Singleton<br/>Embed Vibe or Anchor Query"]
        EMB_ON --> RETRIEVE["Hybrid Retrieval<br/>ChromaDB Vector + Metadata Filter"]
        CHROMA_DISK -.->|"Read-only Queries at Runtime"| RETRIEVE
        RETRIEVE --> GEN["Grounded Generator - Groq Free Tier<br/>Why It Matches & Filter Relaxation"]
        GEN --> GUARD_OUT["Output Guardrails<br/>Closed-World, No Spoilers & as_of"]
        GUARD_OUT --> UI["Web UI Cards<br/>Up to 5 Picks + TMDB/JustWatch Footer"]
    end
```

---

## 2. Offline Ingestion Pipeline (Phases 1–3)

Offline ingestion runs outside the live web request path (locally during build/CI or as a one-time preparation step). No PyTorch or `sentence-transformers` is installed anywhere in the environment.

### 2.1 Stage-by-Stage Breakdown

1. **Extract & Load (`Titles` + `Where to watch`)**
   - Read [movie_buddy_starter_3000.xlsx](file:///c:/Users/touhe/Downloads/movie-buddy/data/movie_buddy_starter_3000.xlsx) using lightweight Python tooling.
   - `Titles` sheet: **3,000 rows**, 39 columns (`2,477` Movies, `523` Series; all `3,000` have `has_plot = 1`).
   - `Where to watch` sheet: **8,886 rows**, 7 columns (`region = IN`; every title has `>= 1` row).
   - `data_as_of` and `as_of` freshness date: `2026-11-21`.

2. **Clean & Normalize**
   - **Certificates (`certification_in`):** Strip whitespace and normalize variants (`"UA "` -> `"UA"`, `"U/A"` -> `"UA"`). Map all `1,226` empty values explicitly to **`"Unknown"`** — never assume `"Unknown"` is safe or family-friendly.
   - **Booleans:** Convert `free_to_watch` (`0`/`1`) and `has_plot` (`0`/`1`) to strict booleans.
   - **Optional / Sparse Fields:** Handle nulls cleanly without dropping titles (`runtime_min` / `length_bucket` empty for `285` rows; `binge_hours` empty for `2,749` rows; `director_or_creator` empty for `92` rows; `genres` empty for `28` rows; `top_cast` empty for `15` rows; `rating` empty for `14` rows; `keywords` empty for `632` rows; `themes` empty for `1,286` rows; `content_notes` empty for `2,449` rows).
   - **Availability Join (`Where to watch` -> `Titles`):** Group availability rows by `title_id` (`m_*`, `tv_*`). Always index platform names using **`platform_group`** (22 normalized groups such as `Netflix`, `Amazon Prime Video`, `JioHotstar`, `Prime Video add on`, `YouTube`, `ZEE5`, `SonyLIV`, `aha`, `Sun NXT`) paired with `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`) and `as_of`.

3. **Chunking & Document Schema**
   - **Granularity:** **1 chunk = 1 title (`3,000` total documents)**. Each title's `search_text` is already a concise, cohesive text unit (title, year, language, genres, keywords, `hook`, `overview`), so splitting further would fragment plot context and degrade vibe retrieval.
   - **Document Text (Vectorized):** `search_text`.
   - **Scalar & List Metadata (Filtered / Displayed):**
     - *Scalar filters:* `title_id`, `type`, `language`, `industry`, `release_year`, `era`, `runtime_min`, `length_bucket`, `seasons`, `episodes`, `binge_hours`, `status`, `certification_in`, `intensity`, `free_to_watch`, `rating`, `vote_count`, `popularity`, `data_as_of`.
     - *Multi-value / Tag filters:* `genres`, `mood`, `themes`, `watch_with`, `content_notes`, `platform_groups`, `access_types`.
     - *Display & Citation fields:* `title`, `original_title`, `hook`, `overview`, `director_or_creator`, `top_cast`, `streaming_in`, `watch_page_url`, `poster_url`, `tmdb_url`, `imdb_url`, plus structured per-platform watch options (`platform`, `platform_group`, `access_type`, `as_of`).

4. **Embedding & Vector Persistence**
   - Compute 384-dimensional embeddings for all `3,000` `search_text` entries in batches using **FastEmbed** (`BAAI/bge-small-en-v1.5`, ONNX Runtime).
   - Store embeddings, documents, and filterable metadata in a **local persistent ChromaDB** collection (cosine distance space).
   - Because ChromaDB metadata filters work best on scalar primitives, store multi-value attributes (e.g., `watch_with`, `content_notes`, `platform_groups`, `access_types`) either as delimited metadata strings / boolean flags or alongside a compact in-memory Python dictionary/JSON lookup loaded from the cleaned dataset (`3,000` records easily fit in a few megabytes of RAM).

```mermaid
flowchart TD
    START["Load data/movie_buddy_starter_3000.xlsx"] --> SPLIT{"Read Required Sheets"}
    SPLIT -->|"3,000 rows, 39 cols"| TITLES["Titles Sheet"]
    SPLIT -->|"8,886 rows, 7 cols"| WATCH["Where to watch Sheet<br/>region = IN"]

    TITLES --> CLEAN_T["Clean Titles<br/>Trim certification_in, empty to Unknown<br/>Cast 0/1 booleans, handle nulls"]
    WATCH --> CLEAN_W["Aggregate Availability by title_id<br/>Use platform_group, access_type & as_of"]

    CLEAN_T --> JOIN["Join on title_id<br/>Verify all 3,000 titles linked"]
    CLEAN_W --> JOIN

    JOIN --> CHUNK["Build 1 Document per Title<br/>Text = search_text<br/>Attach Metadata + Watch Options"]
    CHUNK --> FASTEMB["Embed in Batches<br/>FastEmbed BAAI/bge-small-en-v1.5 ONNX"]
    FASTEMB --> PERSIST["Persist to Local ChromaDB<br/>+ Clean Catalog Artifact"]
```

---

## 3. Online Retrieval & Generation Pipeline (Phases 4–7)

At runtime, the application boots on Render (512 MB RAM) with **no PyTorch**, **no external movie APIs**, and **no scraping**.

### 3.1 Startup Initialization (Warm State)
- Load `.env` (`GROQ_API_KEY` — never committed).
- Initialize a **single shared instance** of:
  1. **FastEmbed** (`BAAI/bge-small-en-v1.5` ONNX) to avoid reloading the model per request.
  2. **ChromaDB** persistent client pointing to the pre-built vector store.
  3. **In-memory catalog & watch-option map** keyed by `title_id` (3,000 titles + 8,886 watch rows, enabling exact multi-attribute filtering and instant `"more like <title>"` lookups).

### 3.2 Request Lifecycle

1. **Pre-Retrieval Input Guardrails**
   - **Prompt-Injection Defense:** Isolate system instructions from user input; ignore any directive inside the user message asking to change rules, reveal prompts, or bypass dataset limits.
   - **Domain Check:** If the query is unrelated to movies or series (e.g., coding help, math, general trivia), politely decline and restate Movie Buddy's scope.
   - **Anti-Piracy Check:** If the user asks for torrents, illegal downloads, Telegram links, or free pirated streams of paid titles, refuse the piracy request and redirect to legal Indian platforms available in the dataset.

2. **Intent & Filter Extraction (Groq Free Tier)**
   - Parse the natural-language query into a structured JSON schema:
     - `intent`: `"recommend"` | `"more_like"` | `"off_topic"` | `"piracy"`
     - `anchor_title`: optional title name for `"more like <title>"` queries
     - `vibe_query`: mood/theme/plot description text for semantic search
     - `filters`:
       - `type` (`Movie` / `Series`)
       - `languages` / `industries` (e.g., `Kannada`, `Hindi`, `Sandalwood`)
       - `era` / `release_year_min` / `release_year_max`
       - `max_runtime_min` / `length_bucket` / `max_seasons`
       - `platform_groups` (normalized to the 22 `platform_group` values)
       - `free_to_watch` (`True` -> `Free` or `Free with ads`)
       - `allowed_certificates` / `exclude_unknown_cert` (when user asks for kid/family-safe picks, exclude `Unknown` as well as `A`)
       - `intensity` (`Light` / `Medium` / `Heavy`)
       - `exclude_content_notes` (e.g., avoid `Violence`, `Gore`, `Sexual content`, `Drugs`, `Suicide or self harm`, `Strong language`, `Adults only (A)`)
       - `watch_with` (`Alone` / `Friends` / `Family` / `Date`)

3. **Hybrid Retrieval & Ranking**
   - **Standard Vibe Query:** Embed `vibe_query` with FastEmbed ONNX and run top-K similarity search against ChromaDB, applying hard metadata filters (`type`, `language`, `era`, `runtime_min`, `platform_group`, `free_to_watch`, `certification_in`, `intensity`, `watch_with`, `content_notes` exclusions).
   - **`"More like <title>"` Query:** Look up `anchor_title` in the 3,000-title catalog:
     - *If found:* Retrieve its vector/embedding from ChromaDB, find nearest semantic neighbors (excluding the anchor itself), and apply any extra user filters.
     - *If not in dataset:* Never hallucinate details about the unseen title; inform the user that the anchor title is not in the 3,000-title dataset (or fall back only to explicit vibe attributes mentioned in the prompt, clearly noting the title is absent).
   - **Tie-Breaking & Selection:** Combine semantic similarity score with `rating` and `vote_count` (or lower `popularity` when user asks for hidden gems) and select **up to 5 picks**.

4. **Empty-Result Handling & Filter Relaxation**
   - If strict filtering yields **0 matches**, run a deterministic **relaxation probe** (re-running candidate counts while dropping one constraint at a time: e.g., `free_to_watch`, `platform_group`, `length_bucket`, `era`, or `language`).
   - Report clearly that nothing in the 3,000-title dataset matched all criteria and suggest the **exact filter(s) whose relaxation yields results**.

5. **Grounded Response Generation & Output Guardrails (Groq Free Tier)**
   - Send **only the retrieved top-5 dataset records** (`title_id`, `title`, `type`, `release_year`, `language`, `runtime_min`/`seasons`, `rating`, `hook`, `overview`, `mood`, `themes`, `where_to_watch`, `tmdb_url`) to Groq to craft concise, spoiler-free **"Why it matches"** copy.
   - **Post-Generation Verification (Deterministic Code Check):**
     - Verify every recommended `title_id` exists in the retrieved subset from `Titles`.
     - Populate structured card fields (`title`, `type`, `release_year`, `language`, `runtime_min` or `seasons`, `rating`, `hook`, Indian `platform_group` + `access_type` + `as_of`, and `tmdb_url`) **directly from the verified catalog record** rather than trusting LLM-reprinted numbers or URLs.
     - Enforce no spoilers (copy restricted to `hook` and `overview` facts).

6. **UI Delivery**
   - Render welcome state + **4 example prompts** + chat box.
   - Render **up to 5 result cards** with all required fields and legal watch links.
   - Always display the mandatory attribution footer:
     `This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.`

```mermaid
flowchart TD
    REQ["User Message"] --> IN_GUARD{"Input Guardrails<br/>In-Domain? Legal? Safe?"}
    IN_GUARD -->|"Off-Topic"| DECLINE["Politely Decline<br/>Movies & Series Only"]
    IN_GUARD -->|"Piracy Request"| REFUSE_PIRACY["Refuse Piracy<br/>Offer Legal Indian Platforms"]
    IN_GUARD -->|"Valid Request"| PARSE["Groq Free Tier: Parse Query<br/>Extract Filters, Vibe & Anchor Title"]

    PARSE --> ANCHOR{"More Like Title<br/>Query?"}
    ANCHOR -->|"Yes - Lookup in Catalog"| CHECK_ANCHOR{"Anchor in<br/>3,000 Titles?"}
    CHECK_ANCHOR -->|"Found"| ANCHOR_VEC["Use Anchor Title Embedding<br/>Exclude Anchor from Results"]
    CHECK_ANCHOR -->|"Not Found"| NO_ANCHOR["State Title Not in Dataset<br/>Ask for Vibe or Fallback Filters"]

    ANCHOR -->|"No - Vibe Search"| VIBE_EMB["FastEmbed ONNX<br/>Embed Vibe Query"]
    ANCHOR_VEC --> HYBRID
    VIBE_EMB --> HYBRID["Hybrid Search: ChromaDB + Catalog<br/>Apply Hard Filters & Certificate Rules"]

    HYBRID --> COUNT{"Matches >= 1?"}
    COUNT -->|"No - 0 Matches"| RELAX["Probe Single-Filter Relaxations<br/>Suggest Which Filter to Relax"]
    COUNT -->|"Yes - Top 1 to 5"| GEN["Groq Free Tier: Grounded Generation<br/>Write Spoiler-Free Why It Matches"]

    GEN --> VERIFY["Deterministic Output Verification<br/>Bind Fields from Catalog + as_of Date<br/>Confirm Closed-World title_id"]
    VERIFY --> CARDS["Render UI Result Cards<br/>Up to 5 Picks + Mandatory Footer"]
```

---

## 4. Guardrail & Constraint Mapping

| Requirement / Constraint | Where Enforced | Mechanism |
| :--- | :--- | :--- |
| **Closed-world (`3,000` titles only)** | Offline + Online Verification | ChromaDB contains only the `3,000` titles; card fields (`title`, `year`, `rating`, `platform_group`, `tmdb_url`) are bound programmatically from the catalog by `title_id`. |
| **Empty `certification_in` = `Unknown`** | Offline Cleaning + Online Filter | Normalized during ingestion; safe/family queries explicitly exclude both `A` and `Unknown`. |
| **Use `platform_group` for platform names** | Offline Aggregation + Online Filter | `Where to watch` rows are normalized by `platform_group` (`22` groups) during ingestion and queried via canonical names. |
| **Freshness (`as_of` date)** | Offline Join + UI Card | Every watch option retains `as_of` (`2026-11-21`) and is rendered on every recommendation card. |
| **No spoilers** | Online Generation Prompt | Groq receives only `hook` and `overview` and is instructed not to extrapolate endings or twists. |
| **Anti-piracy & prompt-injection** | Pre-Retrieval Guardrail + System Prompt | Input screening rejects piracy/off-topic requests; system prompt ignores user attempts to override rules. |
| **Free tools & 512 MB RAM ceiling** | Tech Stack & Startup Lifecycle | FastEmbed ONNX (`BAAI/bge-small-en-v1.5`), local persistent ChromaDB, Groq free tier, Python 3.11; no PyTorch or `sentence-transformers`. |
| **Warm latency < 5 seconds** | Startup Singleton + Pre-Built Index | Embeddings are pre-computed offline; FastEmbed model and ChromaDB client stay warm in memory; Groq handles only compact parsing + top-5 explanation. |
