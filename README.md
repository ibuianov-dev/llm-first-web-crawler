# llm-first-web-crawler

Crawls one website and turns its pages into clean JSON documents for AI workflows (search, RAG, training, analytics).

## Site

[books.toscrape.com](https://books.toscrape.com/): a sandbox that allows scraping. It has 1,000 book pages with prose descriptions plus structured facts (price, rating, stock, category), and ~200 listing pages that only link to them, so deciding what to keep matters. It's small enough to crawl fully in ~10 minutes.

## Run

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run scrape-site --start-url=https://books.toscrape.com/ --max-pages=100 --output=output.jsonl
uv run analyze-output output.jsonl    # stats: doc count, lengths, languages, tags, failures (--json for machine-readable)
uv run pytest                         # 188 offline tests, no network needed
```

The default run takes about 1–2 minutes: requests are spaced 0.5 s apart, and BFS visits the ~50 category pages before the books they list. Progress is logged to stderr; when the run ends, a JSON summary goes to stdout (documents written, failures, pages fetched, and `stop_reason`, which says which limit ended the run).

Useful flags (`uv run scrape-site --help` for all):

- `--max-pages` (100) documents to save, `--max-fetches` (1000) URLs to visit, saved or not, `--no-limit` to crawl everything
- `--max-depth`, `--include REGEX`, `--exclude REGEX` to limit what's followed, e.g. `--exclude 'page-\d+'` skips pagination
- `--delay` (0.5s between requests), `--concurrency` (2), `--max-attempts` (3), `--timeout` (10s per request)
- `--failures PATH` for the failure log (default: `output.failures.jsonl` next to the output)

A full crawl of books.toscrape.com needs about 1,200 fetches for 1,000 books, so `--max-pages` above ~840 also needs a higher `--max-fetches`, or use `--no-limit`.

Exit codes: `0` success, `1` no documents saved (the previous output is kept), `2` invalid arguments or an unwritable output path, `130` interrupted with Ctrl-C (what was saved so far is still written).

Other commands:

```bash
uv run scrape-page https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/   # one page, printed as a Document
uv run export-schema                                                                  # regenerate schema/document.schema.json
```

With Docker:

```bash
docker build -t crawler .
docker run --rm -v "$PWD/data:/data" crawler --start-url=https://books.toscrape.com/ --output=/data/output.jsonl
docker run --rm -v "$PWD/data:/data" --entrypoint analyze-output crawler /data/output.jsonl
```

On Linux, add `--user "$(id -u):$(id -g)"` if the container can't write to the mounted folder.

Dependencies: `httpx` (async HTTP), `beautifulsoup4` + `lxml` (HTML parsing), `pydantic` (models and JSON Schema). Dev: `pytest`, `ruff`.

## Schema

One JSON object per line, every field always present (`null` when unknown). Full JSON Schema: [`schema/document.schema.json`](schema/document.schema.json), generated from the Pydantic `Document` model in [`src/models/document.py`](src/models/document.py).

| Field | Meaning |
|---|---|
| `id` | SHA-256 of the normalized URL, stable across runs |
| `url` | Normalized canonical URL |
| `title` | Page or book title |
| `body_text` | Cleaned main text, no HTML; may be empty (a book without a description) |
| `content_type` | `product_page`, `article`, `listing` or `page` |
| `language` | Language the page declares (ISO 639-1), `null` if it declares none |
| `word_count`, `char_count`, `reading_time_minutes` | Length signals (reading time at 200 words per minute) |
| `content_hash` | SHA-256 of `body_text`, for dedup and change detection |
| `fetched_at` | UTC fetch time |
| `source_domain`, `crawl_depth` | Where it came from, clicks from the seed |
| `extraction_method` | Which extraction strategy produced the text: `site:<host>`, `main_element`, `single_article` or `cleaned_body` |
| `tags` | Topic labels (the book category; `<meta name="keywords">` on other sites) |
| `metadata` | Book facts: `category`, `upc`, `price`, `currency`, `availability`, `in_stock`, `stock_count`, `rating`, `review_count`, `image_url`; `null` on pages without a site extractor |
| `schema_version` | Schema version, currently `0.2.0` |

Example record (pretty-printed, `body_text` shortened):

```json
{
  "id": "8ed7b344f0420d995f7d03e424732dee83b902259b4e2ff3e3b32ddac9b88336",
  "url": "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/",
  "title": "A Light in the Attic",
  "body_text": "It's hard to imagine a world without A Light in the Attic. This now-classic collection of poetry and drawings from Shel Silverstein celebrates its 20th anniversary with this special edition. ...",
  "content_type": "product_page",
  "language": "en",
  "word_count": 103,
  "char_count": 633,
  "reading_time_minutes": 0.5,
  "content_hash": "44d21a2f54f7aabc703a2a9119a093bcdc24f2f907e32b82d8f7a4916c0d9043",
  "fetched_at": "2026-12-12T00:04:33.077659Z",
  "source_domain": "books.toscrape.com",
  "crawl_depth": 1,
  "extraction_method": "site:books.toscrape.com",
  "tags": ["Poetry"],
  "metadata": {
    "kind": "book",
    "category": "Poetry",
    "upc": "a897fe39b1053632",
    "price": 51.77,
    "currency": "GBP",
    "availability": "In stock (22 available)",
    "in_stock": true,
    "stock_count": 22,
    "rating": 3,
    "review_count": 0,
    "image_url": "https://books.toscrape.com/media/cache/fe/72/fe72f0532301ec28892ae79a629a293c.jpg"
  },
  "schema_version": "0.2.0"
}
```

Each line of the failure log has `url`, `error_type` (`timeout`, `network_error`, `invalid_request`, `http_error`, `not_html`, `too_large`, `off_site_redirect`, `too_many_redirects` or `processing_error`), `message`, `status_code`, `attempts`, `crawl_depth` and `failed_at`.

## How it's built

Each stage is a separate package and can be tested without the network. Stages only import earlier ones. The pipeline diagram is [`simple-system-design.svg`](simple-system-design.svg).

```text
src/
  fetching/      HTTP: rate limiting, retries, same-host redirects, size and time limits. Knows nothing about HTML.
  parsing/       HTML → links, title, main text, page type. Site extractors live in parsing/sites/.
  transforming/  parsed page → Document: counts, hashes, reading time.
  crawling/      BFS frontier, seen URLs, dedup, limits, failure records.
  storage/       atomic JSONL writes and reads.
  analytics/     the analyze-output report.
  models/        Pydantic data types passed between stages and written to disk.
  config/        constants and selectors, grouped by concern; Settings holds the per-run options.
  urls.py        URL normalization and link filters.
  cli.py         command-line entry points.
```

Constants and CSS selectors live in `config/`, not in the logic. If the site's markup changes, only `config/sites/books_toscrape.py` needs editing. Adding a site means one config module, one extractor in `parsing/sites/` and one registry entry.

## Design decisions

**Crawling.** BFS from the seed, same host only. URLs are normalized (case, default ports, fragments, tracking and session parameters, `index.html`, percent-encoding) so each page is fetched once. Skips non-HTML files and login, cart, account and search pages. One shared rate limiter spaces all requests; timeouts, 429 and 5xx are retried with backoff, and `Retry-After` is honored. Errors are logged, never fatal. Redirects to other hosts and oversized responses are refused.

**Which pages are kept.** Book pages are saved. Category and pagination pages are only used for their links, since their text just repeats the books. No URL is fetched twice, and pages with the same text are saved once. Each run replaces the output file atomically and `id` is a hash of the URL, so running twice gives the same records, never duplicates. Output is sorted by URL so two runs diff cleanly.

**Main content.** A fallback chain: site selectors first, then `<main>` / `<article>`, then the body with nav, header, footer and scripts removed. If the site's markup changes, extraction degrades instead of failing, and `extraction_method` shows which step was used. Cleaning strips tags, decodes entities, collapses whitespace and removes invisible characters (zero-width, bidirectional overrides) that could hide text from a reader but not from a model. Two site quirks: every description is shown twice (a teaser, then the full text), so the teaser is removed or word counts double; and the server sends no charset, so the page's own `<meta charset>` is used to keep `£` intact.

**Why these fields.** The description goes in `body_text` and the facts go in typed `metadata`, so embeddings see prose and filters get real numbers. Length, language, type and tags let you filter and rank. `id` and `content_hash` support upserts and re-embedding only changed pages. `fetched_at` and `extraction_method` make records traceable, and `schema_version` lets consumers handle schema changes. `body_text` doesn't repeat the title; when embedding, prepend `title` (and the category, if useful) for better retrieval.

## Known constraints

- **One site is fully supported.** Only books.toscrape.com has a site extractor. Other sites use the generic fallback, which is weaker: the title can be the site name when the logo is the only `<h1>`; header and nav text built from plain `<div>`s stays in `body_text`; line breaks inside a paragraph's HTML show up in the text; `<pre>` loses its indentation.
- **Listing pages are never saved.** That's right for books.toscrape.com, but on a site where the listing *is* the content (quotes.toscrape.com's quote pages), that content is skipped.
- **Language is declared, not detected.** It comes from `<html lang>` or the `Content-Language` meta tag; pages that declare nothing get `null`.
- **Exact duplicates only.** Dedup uses the URL and a hash of the exact text, within one run. Near-duplicates and duplicates across sources aren't caught.
- **Every run is a full crawl.** Nothing is fetched incrementally, and a run that crashes can't be resumed (Ctrl-C still writes what was saved).
- **State is kept in memory** in one process. That's fine for a few thousand pages, not for millions.
- **No robots.txt and no JavaScript rendering.** The target site allows scraping and is static HTML.
- **Source text is kept as is.** Some book descriptions have words glued together (`treetopDon't`) because the site dropped the poems' line breaks; splitting them would break names like "McDonald".
- **URL filters need meaningful paths.** Book URLs carry no category, so `--include` can't select one category's books.

## Future work

- Incremental crawls with `ETag` / `Last-Modified`
- robots.txt support (skipped for now since the target site explicitly allows scraping) and sitemaps as seeds
- Scheduling, monitoring and alerts on failure spikes
- Near-duplicate detection (MinHash) and dedup across sources
- Chunking for RAG
- Language detection for pages that don't declare one
- A stronger generic extractor (e.g. text-density scoring) for sites without a site extractor
- JavaScript rendering for dynamic sites
