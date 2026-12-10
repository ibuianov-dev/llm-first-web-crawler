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

- Package skeleton only, created with `uv init --package`: `src/llm_first_web_crawler/__init__.py`.
- `README.md` is empty and is a required deliverable.
- `pyproject.toml` lists `requests`, a leftover. The plan is `httpx` (see decisions below).
- No tests, no modules, no CLI yet. The user will decide the file layout; don't create directories or restructure the package unless asked.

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

## Components

Keep these responsibilities separate. The assignment explicitly grades separation of fetching, parsing and transforming. Each should be testable without the network.

- **Fetcher**: HTTP only. Rate limiting, timeouts, retries, status handling. Returns the final URL, status, headers and HTML, or a failure record. Knows nothing about HTML structure.
- **Parser**: pure functions over HTML. Link extraction, page classification (content vs listing vs skip), main-content and metadata extraction. Site-specific selectors live here, isolated so another site can be added.
- **Transformer**: pure functions over extracted data. Text cleaning, whitespace normalization, hashing, language detection, counts, building the final document object.
- **Storage**: reading existing output, writing JSONL atomically, writing the failure log.
- **Crawler**: the BFS loop that wires the above together. Holds the queue, `seen_urls`, content hashes and counters.
- **CLI**: parses arguments, configures logging, runs the crawler, prints a run summary.

## URL normalization

- Lowercase scheme and host; drop default ports.
- Remove `#fragment` and tracking params (`utm_*`, etc.); sort remaining query params.
- Resolve relative links against the page URL; collapse `../` segments (books.toscrape.com uses many relative paths).
- Treat `index.html` and trailing slashes consistently.
- Honor `<link rel="canonical">` when it points to the same domain.
- Reject: other domains, non-HTTP schemes (`mailto:`, `javascript:`), non-HTML assets (images, PDFs, CSS, JS), and obvious non-content paths (login, signup, cart, search, account).

## Content extraction

Heuristic, with a fallback chain so minor site changes degrade gracefully instead of failing:

1. Site-specific selector (e.g. the product block on books.toscrape.com).
2. Generic semantic containers: `<main>`, `<article>`, `[role=main]`.
3. Cleaned `<body>` with `nav`, `header`, `footer`, `aside`, `script`, `style`, `form` and similar removed.

Record which strategy succeeded (e.g. `extraction_method`) so quality can be audited later.

Cleaning: strip tags, decode entities, normalize whitespace (collapse runs, keep paragraph breaks as single newlines), drop empty or boilerplate lines. Never output raw HTML in `body_text`.

On books.toscrape.com: book pages are the content; category and paginated listing pages are for discovery. Useful structured fields: title, description, category (from breadcrumbs), price, availability, star rating, UPC, number of reviews.

## Document schema (draft)

One JSON object per line. Every document has every field; use `null` for unknown values rather than omitting keys. Publish the final version as a JSON Schema file and in the README.

| Field | Type | Meaning |
|---|---|---|
| `id` | string | `sha256` of the normalized URL. Stable across runs. |
| `url` | string | Normalized canonical URL. |
| `title` | string | Page or product title. |
| `body_text` | string | Cleaned main content. |
| `content_type` | string | e.g. `product_page`, `article`, `doc_page`. |
| `language` | string | ISO 639-1 code from a simple heuristic or library. |
| `word_count` | int | Words in `body_text`. |
| `char_count` | int | Characters in `body_text`. |
| `reading_time_minutes` | number | Derived from `word_count`. |
| `content_hash` | string | `sha256` of `body_text` only (never include `fetched_at`). |
| `fetched_at` | string | ISO 8601 UTC timestamp. |
| `source_domain` | string | Domain crawled. |
| `crawl_depth` | int | BFS depth from the seed. |
| `extraction_method` | string | Which fallback step produced `body_text`. |
| `metadata` | object | Site-specific fields (category, price, rating, availability, UPC...). |
| `schema_version` | string | Bump when the schema changes. |

## Code conventions

- Type hints everywhere; dataclasses (or Pydantic, if the user adds it) for documents, fetch results and failure records.
- Small, pure functions for parsing and transforming so they can be unit-tested with HTML fixtures.
- Use the `logging` module, not `print`, except for the final CLI summary.
- Docstrings and comments explain *why* a heuristic exists, not what the code does line by line.
- No hardcoded site values in the crawler loop. Delays, timeouts, retry counts, limits and filters come from configuration with sensible defaults.
- Dependencies stay minimal and are justified in the README.

## Testing

- Unit tests for URL normalization, link filtering, page classification, extraction, cleaning and document building.
- Use saved HTML fixtures, never live requests, in unit tests.
- Test the idempotency rules: same URL → same `id`; same text → same `content_hash`; re-running doesn't duplicate records.

## Deliverables checklist

- [ ] CLI, e.g. `scrape_site --start-url=<URL> --max-pages=100 --output=output.jsonl`
- [ ] JSONL output that validates against the schema
- [ ] Failure log
- [ ] README: site chosen and why; how to run (dependencies, commands, configuration); schema; design decisions (which pages are kept, how main content is extracted, why these metadata fields help AI workflows); Future Work
- [ ] JSON Schema file
- Bonus: unit tests, configurable URL filters, analytics script (doc count, average length, language distribution), Dockerfile

Future Work ideas worth keeping for the README: incremental crawls with `ETag` / `Last-Modified`, robots.txt support, scheduling, monitoring and alerting, near-duplicate detection (MinHash/SimHash) and dedup across sources, chunking for RAG, JS rendering for dynamic sites.
