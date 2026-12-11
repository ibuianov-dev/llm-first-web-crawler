# AGENTS.md

Context for AI coding agents working on this repository. Read this before making changes.

## What this project is

A take-home assignment for Krew AI: a small, production-minded scraping pipeline that crawls one public website and turns its pages into clean, structured JSON documents ready for AI workflows (search, RAG, fine-tuning, analytics).

The full assignment and the author's reasoning are in `NOTES.md`. The pipeline diagram is `simple-system-design.svg`. If this file and `NOTES.md` disagree, ask the user which one is current.

Reviewers grade five things, so every change should serve at least one of them:

1. **Correctness and reliability**: it runs and produces a sane collection.
2. **Code quality**: readability, structure, naming, comments where needed.
3. **Scraping and parsing approach**: thoughtful crawling, extraction and cleaning.
4. **AI workflow awareness**: the schema and metadata are realistically useful downstream.
5. **Documentation**: someone else can understand and run it quickly.

Scope is deliberately small. This is not a framework or a distributed crawler: it runs locally, handles roughly 100 to a few thousand pages, and stores output as files. Don't add databases, queues, proxies or plugin systems.

## Current state

- **The one-page pipeline is complete.** `uv run scrape-page <url>` fetches one page and prints a validated `Document` as JSON. `uv run export-schema` writes `schema/document.schema.json` from the `Document` model. `uv run pytest` runs 61 offline tests.
- Not built yet: link extraction and filtering, rate limiting, retries, the crawler loop, storage (JSONL output, failure log), the `scrape-site` CLI, README, analytics, Dockerfile.
- Dependencies: `httpx`, `beautifulsoup4`, `lxml`, `pydantic`. Dev: `ruff`, `pytest`.
- `README.md` is empty and is a required deliverable.
- The module layout below is agreed. Add new modules in the same style; don't reorganize it without asking.

## Tooling

- Python 3.12, managed with `uv`. Use `uv add <pkg>` / `uv remove <pkg>`, never `pip install`.
- Run code with `uv run ...`. Tests with `uv run pytest` once pytest is added as a dev dependency (`uv add --dev pytest`).
- The console script is declared in `pyproject.toml` under `[project.scripts]`; update it when the CLI entry point exists.

## Decisions already made

Treat these as settled. Raise concerns, but don't silently change them.

| Topic | Decision |
|---|---|
| Target site | `books.toscrape.com` to start. The user may switch to a richer site (e.g. a docs site) later, so keep site-specific logic isolated. |
| Traversal | BFS from the seed URL. |
| Limit | `--max-pages` counts **saved documents**, not fetched pages. `--max-depth` is optional, added later if time allows. |
| Scope | Same domain as the seed URL only. |
| HTTP client | `httpx`, async, with explicit politeness: a global rate limit / delay between requests, not per-worker sleeps. Keep concurrency low. |
| robots.txt | Not implemented for now; the target site explicitly allows scraping. May be added later (`urllib.robotparser`). |
| Retries | Exponential backoff on timeouts, connection errors, 429 and 5xx, with a max attempt count. Never retry 4xx other than 429. |
| Failures | Logged to a separate JSON/JSONL failure log (URL, error type, status, attempts, timestamp), never crash the run. |
| Storage | Local files, JSONL. No database. |
| Dedup within a run | Never fetch the same normalized URL twice (`seen_urls` set). Skip documents whose `content_hash` was already saved under another URL this run. |
| Dedup across runs | Records are keyed by `id = sha256(normalized_url)`. Re-running updates existing records instead of appending duplicates. |
| Output writes | Atomic: write to `<output>.tmp`, then `os.replace()`. Don't replace the output if a run produced zero documents. |

## Open decisions

Ask the user before settling these:

- Whether a re-run fully replaces the output or merges (upserts) into it. `NOTES.md` leans toward upsert. If upserting, decide what happens to records whose pages are no longer reachable.
- Final document schema (draft below).
- Whether category/listing pages are ever saved as documents, or only followed for links.
- CLI library (`argparse` is enough; `typer`/`click` only if the user wants it) and whether settings also come from a config file.
- How configurable URL filters work (bonus task), e.g. include/exclude regex patterns.

## Pipeline

```text
seed URL → queue
while queue is not empty and saved < max_pages:
    take next URL
    fetch (delay, retries)                      ── failed → log it, continue
    extract links from RAW html → normalize → filter → enqueue unseen, add to seen_urls
    if not a content page → continue
    extract main text and metadata → clean
    if content_hash already seen this run → continue
    enrich → add to documents
write documents atomically
```

Important details that are easy to get wrong:

- **Extract links from the raw HTML**, before cleaning. Cleaning removes nav and sidebars, which hold many links. Pages that aren't saved (listings, duplicates) must still have their links followed.
- **`seen_urls` is separate from saved documents.** Failed and skipped URLs are marked seen too, so they aren't re-fetched in the same run.
- **The content-hash set is per run, in memory.** If it were persisted, a second run would treat every page as a duplicate. When merging with previous output, a page re-fetched under the same `id` is an update, not a duplicate.
- **Normalize the final URL after redirects** as well as discovered links.
- **Empty bodies all share one `content_hash`** (sha256 of `""`, `e3b0c442...`). Some books have no description, so content-hash dedup would keep the first one and drop the rest. Skip the content-hash check when `body_text` is empty. Keep empty-body documents: their metadata is still useful, and consumers can filter on `word_count`.

## Components

Keep these responsibilities separate. The assignment explicitly grades separation of fetching, parsing and transforming. Each should be testable without the network.

Layout of the `src/` package (the import name is `src`, e.g. `from src.parsing.parser import parse_page`). Code is split three ways: **configuration** (values), **models** (data types) and **logic** (functions). Each kind lives in its own place:

```text
cli.py                       argument parsing, logging, running, printing; entry point for `scrape-page`
urls.py                      normalize_url; link filtering will go here too
config/                      VALUES ONLY, no logic
    settings.py              Settings (Pydantic): runtime values a user can change per run (timeout, user agent; later delay, max pages, filters)
    http.py                  HTML media types, Accept header, redirect policy
    urls.py                  allowed schemes, default ports, tracking params, index filenames
    extraction.py            HTML parser backend, noise/block/boilerplate tag lists, main-container and listing selectors, extraction method labels
    enrichment.py            reading speed and rounding for derived signals
    cli.py                   log format, JSON indent
    sites/
        books_toscrape.py    hostname, every CSS selector, table row labels, rating and currency maps
models/                      DATA TYPES ONLY (Pydantic), no logic
    fetch.py                 FetchResult, FetchError
    page.py                  Extraction, ParsedPage
    metadata.py              BookMetadata (site metadata models; becomes a union discriminated by `kind` when a second site is added)
    document.py              Document, ContentType, SCHEMA_VERSION, field patterns: the output contract and source of the JSON Schema file
fetching/
    fetcher.py               create_client, fetch_page. Rate limiting and retries go here. Knows nothing about HTML.
parsing/
    parser.py                parse_page: picks the site or generic extractor, adds page-level facts (canonical URL, language). Link extraction will go here.
    extraction.py            generic fallback extraction, title, page classification
    text.py                  string and HTML-to-text cleaning
    sites/
        __init__.py          SiteExtractor type and the SITE_EXTRACTORS registry, keyed by each site's configured hostname
        books_toscrape.py    extraction logic for the site; reads all selectors from config/sites/books_toscrape.py
transforming/
    transformer.py           build_document: counts, hashes, enrichment into a Document
```

Outside `src/`: `tests/` (pytest; `conftest.py` builds `FetchResult`s from saved pages in `tests/fixtures/`) and `schema/document.schema.json` (generated by `uv run export-schema`; regenerate it whenever `Document` or a metadata model changes).

**Where things go** (the user asked for this split, following SOLID: each module has one reason to change):

- A constant, selector, label, threshold, tag list or lookup table goes in `config/`, in the module for its concern. Logic modules don't define module-level constants; the only exception is a value *derived* from config, such as a regex compiled from a config list (`text.py` does this).
- Values a user can change per run go in `Settings`, are validated by Pydantic and are passed into logic as an argument (`create_client(settings)`), not imported as globals.
- Every data type, including exceptions that carry data, goes in `models/`.
- A site's markup change should only require editing `config/sites/<site>.py`. Adding a site means a config module, an extractor module in `parsing/sites/`, and one registry entry; no other code changes.
- Don't create a catch-all `constants.py`, `utils.py` or `helpers.py`; group by concern.

Import rules, so there are no cycles:

- `config/` imports nothing from the project except `config` itself. `models/` imports only `models` and `config`.
- Logic imports `config` and `models`. Stages depend in pipeline order: `fetching` → `parsing` → `transforming`; a stage never imports a later one.
- Modules in `parsing/sites/` import `extraction`, `text`, `urls`, `config` and `models`, never `parser`.
- Only `cli` (and later the crawler) wires the stages together.

Still to add: **`storage/`** (reading existing output, atomic JSONL writes, failure log) and **`crawling/`** (the BFS loop holding the queue, `seen_urls`, content hashes and counters), each with its values in `config/` and its types in `models/`. The CLI will then run the crawler and print a run summary.

## URL normalization

- Lowercase scheme and host; drop default ports.
- Remove `#fragment` and tracking params (`utm_*`, etc.); sort remaining query params.
- Resolve relative links against the page URL; collapse `../` segments (books.toscrape.com uses many relative paths).
- Treat `index.html` and trailing slashes consistently.
- Honor `<link rel="canonical">` when it points to the same domain.
- `normalize_url` raises `ValueError` on malformed URLs (bad or out-of-range port, broken IPv6). Use `try_normalize_url` (returns `None`) for anything taken from page content: hrefs, canonical links, image sources.
- Known gaps to close in link extraction: `/catalogue` and `/catalogue/` normalize differently (decide whether to merge them or rely on redirects), and `mailto:` / `javascript:` URLs pass through `normalize_url` unchanged, so the link filter must reject non-HTTP schemes before anything is queued.
- Reject: other domains, non-HTTP schemes (`mailto:`, `javascript:`), non-HTML assets (images, PDFs, CSS, JS), and obvious non-content paths (login, signup, cart, search, account).

## Content extraction

Heuristic, with a fallback chain so minor site changes degrade gracefully instead of failing:

1. Site-specific selector (e.g. the product block on books.toscrape.com).
2. Generic semantic containers: `<main>`, `<article>`, `[role=main]`.
3. Cleaned `<body>` with `nav`, `header`, `footer`, `aside`, `script`, `style`, `form` and similar removed.

Record which strategy succeeded (e.g. `extraction_method`) so quality can be audited later.

Known weaknesses of the generic path, which on books.toscrape.com only runs as a fallback; fix them if the target becomes a docs or blog site:

- Newlines inside a paragraph's HTML source become line breaks in `body_text`; whitespace inside text nodes should be collapsed before block newlines are inserted.
- `<pre>` loses its indentation, which breaks code samples.
- Heading anchors (`¶`, class `headerlink`), "Table of Contents" blocks and empty trailing headings stay in the text; `og:title` can still include the site name.

Cleaning: strip tags, decode entities, normalize whitespace (collapse runs, keep paragraph breaks as single newlines), drop empty or boilerplate lines. Never output raw HTML in `body_text`.

On books.toscrape.com: book pages are the content; category and paginated listing pages are for discovery. Useful structured fields: title, description, category (from breadcrumbs), price, availability, star rating, UPC, number of reviews.

- A book's `body_text` is its description only. Price, rating, stock and so on go in `metadata`, so embeddings see prose and filters see structured values.
- Every description starts with a ~375-character teaser cut off mid-word, then repeats the full text, and ends with a literal "...more". Both are stripped; otherwise word counts double. About 1% of teasers differ from the full text in whitespace (`Six ,the` vs `Six , the`), so the repeat is found and compared with whitespace ignored (fixture: `book_teaser_whitespace_differs.html`).
- Listing pages are recognized by `article.product_pod`. A category can contain a single card, so the generic "one `<article>` means an article" rule must not run on this site.
- The server sends `Content-Type: text/html` without a charset. Parse the raw bytes so the `<meta charset>` is used; decoding as Latin-1 turns `£` into `Â£`.

## Document schema (draft)

One JSON object per line. Every document has every field; use `null` for unknown values rather than omitting keys. The Pydantic `Document` in `models/document.py` is the source of truth: generate the JSON Schema file from `Document.model_json_schema()` rather than writing it by hand, and keep this table and the README in sync with it. `content_type` is one of `product_page`, `article`, `listing`, `page`.

| Field | Type | Meaning |
|---|---|---|
| `id` | string | `sha256` of the normalized URL. Stable across runs. |
| `url` | string | Normalized canonical URL. |
| `title` | string or null | Page or product title. |
| `body_text` | string | Cleaned main content; may be empty (e.g. a book with no description). |
| `content_type` | string | One of `product_page`, `article`, `listing`, `page`. |
| `language` | string or null | ISO 639-1 code the page declares in `<html lang>` or `Content-Language` meta. Not detected from the text. |
| `word_count` | int | Words in `body_text`. |
| `char_count` | int | Characters in `body_text`. |
| `reading_time_minutes` | number | `word_count` / 200, one decimal. |
| `content_hash` | string | `sha256` of `body_text` only (never include `fetched_at`). |
| `fetched_at` | string | ISO 8601 UTC timestamp. |
| `source_domain` | string | Host crawled. |
| `crawl_depth` | int | BFS depth from the seed. |
| `extraction_method` | string | Which strategy produced `body_text`: `site:<host>`, `main_element`, `single_article` or `cleaned_body`. |
| `tags` | array of strings | Topic labels for filtering: the book category, or `<meta name="keywords">` on generic pages. |
| `metadata` | object or null | `BookMetadata` (`kind`, `category`, `upc`, `price`, `currency`, `availability`, `in_stock`, `stock_count`, `rating`, `review_count`, `image_url`) for book pages; null otherwise. |
| `schema_version` | string | Currently `0.2.0`. Bump when the schema changes. |

## Code conventions

- Type hints everywhere.
- **Pydantic for every data model** (required): the output `Document`, `Settings`, failure records, data read back from previous output, and the values passed between stages (`FetchResult`, `Extraction`, `ParsedPage`). Don't use dataclasses, `NamedTuple` or plain dicts for structured data. Models live in `models/` (`Settings` in `config/settings.py`). Use `model_config = ConfigDict(frozen=True, extra="forbid")`, and on models that are written to disk put constraints and descriptions in `Field(...)` so the generated JSON Schema is informative.
- Small, pure functions for parsing and transforming so they can be unit-tested with HTML fixtures.
- Use the `logging` module, not `print`, except for the final CLI summary.
- **No comments or docstrings.** Code must be readable on its own: use descriptive names (`url_after_redirects`, `removed_with_ancestor`), extract small well-named helpers (`_strip_index_filename`, `_is_explicitly_not_html`), and name intermediate values instead of explaining them. If something seems to need a comment, rename or restructure it. The *why* behind heuristics and site quirks belongs in this file and the README. The one exception is `Field(description=...)` on Pydantic models written to disk, because it generates the JSON Schema.
- No hardcoded site values in the crawler loop. Delays, timeouts, retry counts, limits and filters come from configuration with sensible defaults.
- Dependencies stay minimal and are justified in the README.

## Testing

- Unit tests for URL normalization, link filtering, page classification, extraction, cleaning and document building.
- Use saved HTML fixtures, never live requests, in unit tests. Test the fetcher with `httpx.MockTransport`.
- Keep a test that breaks the site selectors and checks generic extraction takes over; it backs the "robust to site changes" claim.
- Write zero-width and other invisible characters in source as `\N{NAME}` escapes, never as raw characters.
- Test the idempotency rules: same URL → same `id`; same text → same `content_hash`; re-running doesn't duplicate records.

## Deliverables checklist

- [ ] CLI, e.g. `scrape_site --start-url=<URL> --max-pages=100 --output=output.jsonl`
- [ ] JSONL output that validates against the schema
- [ ] Failure log
- [ ] README: site chosen and why; how to run (dependencies, commands, configuration); schema; design decisions (which pages are kept, how main content is extracted, why these metadata fields help AI workflows); Future Work
- [x] JSON Schema file (`schema/document.schema.json`)
- Bonus: unit tests, configurable URL filters, analytics script (doc count, average length, language distribution), Dockerfile

Future Work ideas worth keeping for the README: incremental crawls with `ETag` / `Last-Modified`, robots.txt support, scheduling, monitoring and alerting, near-duplicate detection (MinHash/SimHash) and dedup across sources, chunking for RAG, JS rendering for dynamic sites.
