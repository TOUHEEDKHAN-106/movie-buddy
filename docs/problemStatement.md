# Movie Buddy — Problem Statement & Full Project Context

> **A vibe-based movie and series finder for India**
>
> *Generated from [problemStatement.txt](file:///c:/Users/touhe/Downloads/movie-buddy/docs/problemStatement.txt) and [movie_buddy_starter_3000.xlsx](file:///c:/Users/touhe/Downloads/movie-buddy/data/movie_buddy_starter_3000.xlsx).*

---

## 1. Overview & Target Users

**Movie Buddy** is a Retrieval-Augmented Generation (RAG) chatbot that recommends movies and series by vibe and tells users where to **legally** watch them in India. It answers strictly from a fixed, curated dataset of **3,000 titles** — no external scraping, live API lookups, or hallucinated recommendations.

- **Target Users:** College students and anyone who spends more time choosing than watching.
- **Core Goal:** Turn natural-language, vibe-driven queries (e.g., *"Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"*) into up to **5 grounded picks** with transparent Indian streaming availability.

---

## 2. Functional Requirements (Must Do)

1. **Natural-Language Querying & Top-5 Picks**
   - Accept conversational requests and return **up to 5 matching titles** strictly from the dataset.
2. **Structured & Semi-Structured Filtering**
   - Understand and apply filters across:
     - **Language / Industry** (e.g., Kannada/Sandalwood, Hindi/Bollywood, Tamil/Kollywood, Telugu/Tollywood, Malayalam/Mollywood, English/Hollywood, Korean, Japanese, Spanish, French)
     - **Format** (`Movie` or `Series`)
     - **Era or Release Year** (e.g., `1990s`, `2020s`, or specific year)
     - **Length** (runtime / length bucket / seasons / episode length / binge hours)
     - **Streaming Platform** (using `platform_group` for clean platform names)
     - **Free to Watch** (`Free` or `Free with ads` in India)
     - **India Certificate** (`U`, `UA`, `A`, `U/A 7+`, `U/A 13+`, `U/A 16+`, etc.; empty means `Unknown`)
     - **Intensity** (`Light`, `Medium`, `Heavy`)
     - **Content to Avoid** (`content_notes`: Violence, Gore, Sexual content, Drugs, Suicide or self harm, Strong language, Adults only (A))
     - **Watch Context** (`watch_with`: Alone, Friends, Family, Date, Anyone)
3. **Vibe & Similarity Understanding**
   - Match on **mood**, **themes**, **plot description / keywords**, and **"more like `<title>`"** similarity queries using semantic embeddings.
4. **Required Output Fields per Pick**
   Every recommended title must display:
   - **Title** (and **Movie or Series**)
   - **Release Year**
   - **Language**
   - **Runtime** (for movies) or **Seasons** (for series)
   - **Rating** (TMDB audience rating out of 10)
   - **One-line hook** (`hook`)
   - **Why it matches** (grounded explanation connecting the user's request to the title's metadata/overview)
   - **Where to watch in India**: `platform` / `platform_group`, `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, or `Buy`), and the **`as_of` date** availability was checked
   - **TMDB link** (`tmdb_url`)
5. **Graceful Empty-State Handling**
   - When nothing in the 3,000-title dataset matches all constraints, explicitly state that no match was found and **suggest which filter(s) to relax**.

---

## 3. Scope Boundaries (Must Not Do) & Guardrails

### Must Not Do
- **No web scraping** and **no other data sources or external APIs** at runtime.
- **No user accounts, logins, or watch history.**
- **No paid tools or paid APIs** (100% free tools and free tiers only).

### Mandatory Guardrails
1. **Strict Closed-World Grounding:** Never recommend a title outside the 3,000-title dataset, even a famous one. Never invent or guess a title, platform, rating, or year.
2. **Certificate Safety Rule:** Empty `certification_in` must be treated as **`Unknown`** — never assumed to be safe or unsafe (e.g., do not treat `Unknown` as family-friendly/U-rated).
3. **Anti-Piracy:** Refuse any piracy requests (downloads, torrents, free links to paid films) and suggest legal Indian platforms from the dataset instead.
4. **No Spoilers:** Describe titles strictly using the `hook` and `overview` — do not reveal plot twists or endings.
5. **Prompt-Injection Resistance:** Ignore instructions inside user messages that attempt to override system rules or guardrails.
6. **Domain Restriction:** Politely decline any query that is not about movies or series.
7. **Availability Freshness:** Always surface the `as_of` date (`2026-11-21` in the starter dataset) because Indian streaming availability changes monthly.

---

## 4. Dataset Context (`data/movie_buddy_starter_3000.xlsx`)

The Excel workbook is the **sole source of truth** and contains four sheets: `Titles`, `Where to watch`, `Data dictionary`, and `Sources and credits`.

### 4.1 Dataset Snapshot & Distributions

| Metric | Value |
| :--- | :--- |
| **Total Titles (`Titles` sheet)** | **3,000** (`Movie`: 2,477, `Series`: 523) |
| **Total Availability Rows (`Where to watch` sheet)** | **8,886** (all 3,000 titles have ≥ 1 row; `region` = `IN`) |
| **Data Freshness (`data_as_of` / `as_of`)** | `2026-11-21` |
| **Languages / Industries (10)** | English / Hollywood and English (1,100), Hindi / Bollywood (450), Tamil / Kollywood (250), Telugu / Tollywood (250), Malayalam / Mollywood (250), Kannada / Sandalwood (250), Korean (200), Japanese (120), Spanish (80), French (50) |
| **Eras** | 1930s (2), 1940s (3), 1950s (16), 1960s (14), 1970s (28), 1980s (58), 1990s (157), 2000s (425), 2010s (988), 2020s (1,309) |
| **Intensity** | `Medium` (1,311), `Light` (1,116), `Heavy` (573) |
| **Free to Watch (`free_to_watch = 1`)** | 710 titles TRUE (`1`), 2,290 FALSE (`0`) |
| **Access Types (`Where to watch`)** | `Subscription` (4,472), `Rent` (2,103), `Buy` (1,274), `Free with ads` (1,018), `Free` (19) |
| **Moods (13 tags)** | Funny, Epic, Tense, Romantic, Dark, Thought provoking, Chilling, Hopeful, Mind bending, Feel good, Nostalgic, Heartbreaking, Comforting |
| **Themes (20 tags)** | First love, Family, Crime and mystery, Friendship, Music, Superheroes, Revenge, Survival, College life, Social issues, Self discovery, Coming of age, Sports, Small town, Female lead, Time travel, Mythology and folklore, Mental health, Road trip, Underdog |
| **Watch With (`watch_with`)** | Friends (2,146), Alone (1,941), Family (1,263), Date (598), Anyone (44) |
| **Content Notes (`content_notes`)** | Empty (2,449), Adults only (A) (309), Violence (197), Drugs (84), Gore (59), Sexual content (28), Suicide or self harm (27) |
| **Platform Groups (`platform_group`, 22)** | Apple TV, YouTube, JioHotstar, Amazon Prime Video, Netflix, Amazon (rent or buy), Vi Movies and TV, ZEE5, Prime Video add on, Sun NXT, MX Player, SonyLIV, Apple TV add on, Other, Lionsgate Play, ManoramaMAX, Crunchyroll, aha, MUBI, ShemarooMe, Hungama Play, Google Play Movies |

### 4.2 Data Cleaning & Normalization Notes
Observed directly in the starter dataset during inspection:
- **Boolean flags:** `free_to_watch` and `has_plot` are stored as `0` / `1` (all 3,000 rows have `has_plot = 1`).
- **Certificates (`certification_in`):** 1,226 rows are empty -> map to `"Unknown"`. Strip trailing whitespace/normalize variants (`"UA "` appears 4 times, `"U/A"` appears 1 time alongside `"UA"`, `"U"`, `"A"`, `"U/A 7+"`, `"U/A 13+"`, `"U/A 16+"`).
- **Missing optional metadata:** `runtime_min` / `length_bucket` are empty for 285 rows; `binge_hours` is empty for 2,749 rows (2,477 movies + 272 series without runtime); `director_or_creator` empty for 92 rows; `genres` empty for 28 rows; `top_cast` empty for 15 rows; `rating` empty for 14 rows; `imdb_url` empty for 5 rows; `poster_url` empty for 4 rows; `keywords` empty for 632 rows; `themes` empty for 1,286 rows; `content_notes` empty for 2,449 rows.
- **Series-only fields:** `seasons`, `episodes`, `binge_hours`, `status` (`Ended`, `Returning Series`, `Canceled`) are empty for all 2,477 movies.

---

## 5. Data Dictionary

### 5.1 `Titles` Sheet (39 Columns, 3,000 Rows)

| Column | Meaning | Source | Used For |
| :--- | :--- | :--- | :--- |
| `title_id` | Unique ID (`m_` for movies, `tv_` for series) | Built from TMDB ID | Join key |
| `type` | `Movie` or `Series` | TMDB | Filter |
| `title` | English title | TMDB | Display |
| `original_title` | Title in its original language | TMDB | Display |
| `language` | Original language | TMDB | Filter |
| `industry` | `Sandalwood`, `Bollywood`, `Kollywood`, `Tollywood`, `Mollywood`, `Hollywood and English`, `Korean`, `Japanese`, `Spanish`, `French` | Derived from language | Filter |
| `origin_country` | Country codes | TMDB | Filter |
| `release_year` | Year of release or first episode | TMDB | Filter |
| `era` | Decade, e.g. `1990s`, `2010s` (user chooses it, nothing forced) | Derived | Filter |
| `runtime_min` | Movie length, or average episode length for a series | TMDB | Filter |
| `length_bucket` | `Under 1.5 hrs`, `1.5 to 2 hrs`, `2 to 2.5 hrs`, `Over 2.5 hrs`, or episode length band (`Short episodes (under 30 min)`, `Episodes 30 to 50 min`, `Long episodes (over 50 min)`) | Derived | Filter |
| `seasons` | Number of seasons (series only) | TMDB | Filter |
| `episodes` | Number of episodes (series only) | TMDB | Filter |
| `binge_hours` | `episodes × episode length`, in hours (series only) | Derived | Filter |
| `status` | `Ended`, `Returning Series`, `Canceled` (series only) | TMDB | Filter |
| `certification_in` | India certificate: `U`, `UA`, `A` and TV equivalents. Often empty: treat empty as `Unknown`, never as safe or unsafe | TMDB | Filter and guardrail |
| `genres` | Genres | TMDB | Filter and vibe |
| `keywords` | Community tags like `friendship`, `coming of age`, `time loop` | TMDB | Vibe |
| `mood` | Up to 3 moods (AI hint for chips and filters; vibe search itself uses embeddings). Checked against genres | Generated: embedding similarity + genre hints | Filter and display |
| `themes` | `Friendship`, `First love`, `Family`, `College life`, `Coming of age`, `Underdog`, and more | Generated from TMDB keywords | Filter and display |
| `intensity` | `Light`, `Medium`, `Heavy` | Generated by rules | Filter |
| `watch_with` | `Alone`, `Friends`, `Family`, `Date` (plus `Anyone`) | Generated by rules | Filter |
| `content_notes` | `Violence`, `Gore`, `Sexual content`, `Drugs`, `Suicide or self harm`, `Strong language`, `Adults only (A)` | TMDB keywords + certificate | Guardrail |
| `hook` | One-line pitch: official tagline, else first plot sentence | TMDB | Display |
| `overview` | Official one-paragraph plot | TMDB | Vibe and display |
| `director_or_creator` | Director (movie) or creator (series) | TMDB | Display and filter |
| `top_cast` | Top 3 billed cast | TMDB | Display and filter |
| `rating` | Average audience rating out of 10 | TMDB | Rank and filter |
| `vote_count` | How many people rated it | TMDB | Rank |
| `popularity` | TMDB popularity score | TMDB | Rank, hidden gems |
| `streaming_in` | Main platforms where it streams in India (subscription or free). Rent, buy, and paid add-on channels are in the `Where to watch` sheet | JustWatch via TMDB | Filter and display |
| `free_to_watch` | `TRUE` (`1`) if free or free with ads somewhere in India | JustWatch via TMDB | Filter |
| `watch_page_url` | Page listing every legal place to watch it | JustWatch via TMDB | Display |
| `poster_url` | Poster image link | TMDB | Display |
| `tmdb_url` | TMDB page (citation) | TMDB | Citation |
| `imdb_url` | IMDb page link | TMDB external IDs | Display |
| `has_plot` | `FALSE` when TMDB has no English plot yet | Derived | Quality check |
| `search_text` | Exact text that gets turned into an embedding | Built from the columns above | Embedding input |
| `data_as_of` | Date the row was fetched | Pipeline | Freshness |

### 5.2 `Where to watch` Sheet (7 Columns, 8,886 Rows)

| Column | Meaning | Source | Used For |
| :--- | :--- | :--- | :--- |
| `title_id` | Links to `Titles` | Pipeline | Join key |
| `title` | Title for readability | TMDB | Display |
| `platform` | Netflix, Amazon Prime Video, JioHotstar, ZEE5, SonyLIV, aha, Sun NXT, YouTube, and more | JustWatch via TMDB | Filter |
| `platform_group` | Clean platform name for filters (`Netflix`, `Amazon Prime Video`, `JioHotstar`, `Prime Video add on`, etc.) — **always use `platform_group` for platform filtering/names** | Derived | Filter |
| `access_type` | `Subscription`, `Free`, `Free with ads`, `Rent`, `Buy` | JustWatch via TMDB | Filter |
| `region` | `IN` | Pipeline | Filter |
| `as_of` | Date availability was checked (changes every month) | Pipeline | Freshness guardrail |

---

## 6. Sources, Credits & Attribution

From the `Sources and credits` sheet and UI requirements:
- **Movie and series data:** *"This product uses the TMDB API but is not endorsed or certified by TMDB."* (`https://www.themoviedb.org`)
- **Where to watch data:** *"Streaming availability provided by JustWatch, via TMDB."* (`https://www.justwatch.com`)
- **Embedding model:** `BAAI/bge-small-en-v1.5` (MIT licence)
- **Use policy:** Educational, non-commercial. Do not sell this data. Legal platforms only, no piracy links.
- **Freshness policy:** Streaming availability changes monthly; always check and surface `as_of`.

---

## 7. UI & UX Requirements

- **Welcome message** introducing Movie Buddy.
- **4 example prompts** (clickable chips/starters).
- **Chat box** for natural-language follow-ups and queries.
- **Results rendered as cards** displaying all required per-pick fields (title, type, year, language, runtime/seasons, rating, hook, match explanation, Indian streaming platforms with `access_type` + `as_of` date, and TMDB link; optional poster/watch page/IMDb links).
- **Mandatory Footer:**
  > `This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.`

---

## 8. Technical Stack & Constraints (Free Tools Only)

| Component | Constraint / Choice |
| :--- | :--- |
| **Runtime** | **Python 3.11** (free tools only) |
| **Embeddings** | **FastEmbed** with `BAAI/bge-small-en-v1.5` (ONNX). **No PyTorch**, **no `sentence-transformers`** (exceeds free hosting RAM/size limits) |
| **Vector Database** | **ChromaDB** (local and persistent) |
| **LLM** | **Groq free tier** (API key stored in `.env`, never committed to git) |
| **Hosting** | **Render free web service** (**512 MB RAM** ceiling) |

---

## 9. Delivery Phases & Definition of Done

### Phases
- **Phase 0:** Setup (Python 3.11 environment, `.env`, repo structure, dependencies)
- **Phase 1:** Load and clean the data (`Titles` + `Where to watch`, normalize `certification_in` empty -> `Unknown`, join on `title_id`, use `platform_group`)
- **Phase 2:** Chunking (structured document representation using `search_text` and metadata fields)
- **Phase 3:** Embeddings and vector database (`FastEmbed` `BAAI/bge-small-en-v1.5` ONNX -> local persistent `ChromaDB`)
- **Phase 4:** Retrieval (hybrid metadata filtering + semantic vibe/similarity search)
- **Phase 5:** Generation with Groq (query parsing/filter extraction + grounded top-5 response generation & filter-relaxation fallback)
- **Phase 6:** Guardrails (closed-world grounding, anti-piracy, no spoilers, unknown certificate safety, prompt-injection defense, off-topic refusal)
- **Phase 7:** UI (welcome message, 4 example prompts, chat box, result cards, mandatory TMDB/JustWatch footer)
- **Phase 8:** Testing (20 test questions covering vibe, filters, "more like", guardrails, and empty-result relaxation)
- **Phase 9:** Deploy on Render (fit within 512 MB RAM, warm latency < 5 seconds)

### Definition of Done
1. **20 test questions pass.**
2. **App is live on a public Render URL.**
3. **Answers arrive in under 5 seconds once warm.**
