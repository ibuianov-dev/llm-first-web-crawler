# llm-first-web-crawler

Crawls one website and turns its pages into clean JSON documents for AI workflows (search, RAG, training, analytics).

## Site

[books.toscrape.com](https://books.toscrape.com/): a sandbox that allows scraping. It has 1,000 book pages with prose descriptions plus structured facts (price, rating, stock, category), and ~200 listing pages that only link to them, so deciding what to keep matters. It's small enough to crawl fully in ~10 minutes.

## Run

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run scrape-site --start-url=https://books.toscrape.com/ --max-pages=100 --output=output.jsonl
uv run analyze-output output.jsonl    # stats: doc count, lengths, languages, tags, failures
uv run pytest                         # offline tests
```

Useful flags (`uv run scrape-site --help` for all):

- `--max-pages` (100) documents to save, `--max-fetches` (1000) URLs to visit, `--no-limit` to crawl everything
- `--max-depth`, `--include REGEX`, `--exclude REGEX` to limit what's followed
- `--delay` (0.5s between requests), `--concurrency` (2), `--max-attempts` (3), `--timeout` (10s)

Failed URLs go to `output.failures.jsonl`. With Docker:

```bash
docker build -t crawler .
docker run --rm -v "$PWD/data:/data" crawler --start-url=https://books.toscrape.com/ --output=/data/output.jsonl
```

Dependencies: `httpx` (async HTTP), `beautifulsoup4` + `lxml` (HTML parsing), `pydantic` (models and JSON Schema).

## Schema

One JSON object per line. Full JSON Schema: [`schema/document.schema.json`](schema/document.schema.json).

| Field | Meaning |
|---|---|
| `id` | SHA-256 of the normalized URL, stable across runs |
| `url` | Normalized canonical URL |
| `title` | Page or book title |
| `body_text` | Cleaned main text, no HTML |
| `content_type` | `product_page`, `article`, `listing` or `page` |
| `language` | Language the page declares (ISO 639-1) |
| `word_count`, `char_count`, `reading_time_minutes` | Length signals |
| `content_hash` | SHA-256 of `body_text`, for dedup and change detection |
| `fetched_at` | UTC fetch time |
| `source_domain`, `crawl_depth` | Where it came from, clicks from the seed |
| `extraction_method` | Which extraction strategy produced the text |
| `tags` | Topic labels (the book category) |
| `metadata` | Book facts: `category`, `upc`, `price`, `currency`, `availability`, `in_stock`, `stock_count`, `rating`, `review_count`, `image_url` |
| `schema_version` | Schema version, currently `0.2.0` |

## Design decisions

**Crawling.** BFS from the seed, same host only. Skips non-HTML files and login, cart, account and search pages. One shared rate limiter spaces all requests; timeouts, 429 and 5xx are retried with backoff. Errors are logged, never fatal. Redirects to other hosts and oversized responses are refused.

**Which pages are kept.** Book pages are saved. Category and pagination pages are only used for their links, since their text just repeats the books. No URL is fetched twice, and pages with the same text are saved once. Each run replaces the output file atomically and `id` is a hash of the URL, so running twice gives the same records, never duplicates.

**Main content.** A fallback chain: site selectors first, then `<main>` / `<article>`, then the body with nav, header, footer and scripts removed. If the site's markup changes, extraction degrades instead of failing, and `extraction_method` shows which step was used. Two site quirks: every description is shown twice (a teaser, then the full text), so the teaser is removed or word counts double; and the server sends no charset, so the page's own `<meta charset>` is used to keep `£` intact.

**Why these fields.** The description goes in `body_text` and the facts go in typed `metadata`, so embeddings see prose and filters get real numbers. Length, language, type and tags let you filter and rank. `id` and `content_hash` support upserts and re-embedding only changed pages. `fetched_at` and `extraction_method` make records traceable.

## Future work

- Incremental crawls with `ETag` / `Last-Modified`
- robots.txt support (skipped for now since the target site explicitly allows scraping) and sitemaps as seeds
- Scheduling, monitoring and alerts on failure spikes
- Near-duplicate detection (MinHash) and dedup across sources
- Chunking for RAG
- Language detection for pages that don't declare one
- JavaScript rendering for dynamic sites
