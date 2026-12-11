### Initial Project Understanding
This is a small but production-minded web crawler. It scrapes the pages, goes to other pages until a specified limit is reached and generates the JSON documents. That data is used for the future AI collections workflow like search, RAG, analytics and so on. Thats why it's important not to just create a web crawler and scrabe content but make the content easily digestable for the AI systems that need that data. The task is not to create a full framework but clear structure

### Given Requirements
- Starts from a seed URL and only crawls this particular domain
- Follows internal linkes up to some limit (max depth or max pages)
- Avoids duplicate pages
- Avoids non-content pages (e.g. login pages, search results)
- Small delay between requests
- Error handling & logging the problematic pages without crashing the run
- Extract title, url, main body_text (not nav, footer)
- Remove boilerbplate where practical
- Normalize whitespace
- Stripe HTML tags
- **! Reasonable heuristic approach !**
- The extracted content add fields that make it easier for AI workflows to process:
    - word_count
    - char_count
    - language
    - content_type
    - fetched_at
    - Optionally can add any other fields that might be helpful
- Define a clear JSON schema/s that all objects follow consistently 
- Store the final collection as newline-delimited JSON or a single JSON array
- Ensure the output is a valid JSON and can be consumed by other tools
- Idempotency: running the script twice shouldn't create duplicates
- Reasonable separation between fetching, parsing and transforming
- Document the process:
    - Site chosen and why
    - How to run the scraper
    - The schema
    - Design decisions
- Add a "Future Work" section for the suggestion of what could also be done to take the project to the next level

- Optional Bonus Tasks:
    - Tests: unit tests for parsing and transforming functions
    - Configurable filters. For example scrape only URLs that have a /docs/ pattern in them
    - Simple analytics. Number of docs, average length, language distribution
    - Dockerfile to run the scaper in a container

### How the project is being evaluated
- Correctness & reliability
- Code quality
- Scraping & parsing approach
- AI workflow awareness
- Documentation

### My Thoughts
- I am not sure what the scale of this web-crawler is but the scale would define how to design the system for this project. Since it says "a small, production-minded scraping pipeline" and uses 100 max pages limit in a deliverable function CLI example I assume it's not a distributed web cralwer that is supposed to craw a billion web pages every month to train LLM from scratch but rather a tool to generate data to empower LLM workflows. Also the description says that I my priority is heuristic and clear structure. I think I should develop the project fully locally without a separate database or separate. It would store the JSON objects in a specified file directory. I might change my mind on a database later on but from the description it looks like I should implement the whole thing locally.
- **Crawling Approach: BFS vs DFS**. The crawling from page to page can be implemented with bfs or dfs. I believe that dfs in not a good fit here because it goes in depth and you get to the least relevant pages from the seed url very quickly compared to bfs. BFS is a standard for almost all web-crawlers out there and I will use it here too.
- **Limit: Max Pages vs Max Depth**. These two options reach different goals. If you know that you need to traverse strictly thru 3 levels from the seed page then max depth makes sense here. However max depth is unpredictable for how much data you will actually get. With some seed urls 5 levels would result in 5 websites and with others 5 levels can easily be more than a thousand pages. Pages themselves can have different amount of content too so max pages doesn't make it absolutely balanced but it gives you a good estimate of how much data you will get. I will start with the max pages limit in mind but if I have time I will implement max depth too which would be a part of a configuration file.
- The requirements say I also need to focus on small delay between the requests. Therefore a default python requests library is not a fit because of sync requests. I will use httpx to get advantage of its async requests. Even though we can process a bunch of requests asynchronosly with httpx it's important to keep in mind rate limiting and politeness when it comes to web crawling so the IP doesn't get banned. Theres an option with rotating proxies to avoid that but it's out of scope for this implementation. Also its expensive and not as fast.
- **Robots.txt**. The ethical part is not mentioned in the description and whether I should check for robots.txt rules before scraping but it gives example links such as quotes.toscrape.com and books.toscrape.com which are explicitly allowed to be scraped. For that reason I will leave out robots.txt for this implementation. Might get to it if I have extra time.
- **Webiste to scrape**. I will target books.toscrape.com. another option in the description is quotes.toscrape.com but it's as primitive as it gets. books.toscrape.com is not so diverse either but it looks like a little more complicated website to crawl that has more data. That's the website I will start with but I'll probably switch to another one for more advanced scraping. 
- **Idempotency**. Idempotency would be reached with several steps. First is normalizing and hashing the fatched urls and storing them as keys for the JSON data so we don't fetch the same webpage twice but rather update the existing data if it was already fetched in the past. Sometimes there can be a scenerio where the link is different but the content is identical. Thats why after we normalized the page content/text/metadata we also hash it and check if it has already been fetched or not. Never fetch the same url twice within one run and update it if the url is already in a JSON. Later I changed my mind on updating: every run writes a fresh file that replaces the old one, and since the id is a hash of the normalized url two runs give the same records anyway, so there's nothing to merge.
- **Logging and Error Handling**. use exponential backoffs for retries and use a separate JSON to document requests that couldn't be handled. Would be useful for analytics. Don't retry 404 errors.

### High Level System Design
In words:
seed URL -> queue
while queue is not empty and saved < max_pages:
    take next URL
    fetch (robots check, delay, retries) - failed -> log it, continue
    extract links -> normalize -> filter -> add unseen ones to queue and seen_urls
    if not a content page -> continue
    extract main text and metadata -> clean
    if content_hash already seen -> continue
    enrich -> add to documents
write documents atomically

Also added a visualized version:
![system design](/simple-system-design.svg)

### One Page Implementation
Before building the whole crawler I decided to first make it work for just one page and get the fetch -> parse -> transform path right, since everything else (BFS loop, storage, retries) builds on top of it.
- **bs4 vs selectolax**. selectolax is faster but parsing a book page takes ~2ms while the delay between requests is way longer so speed doesnt matter here. bs4 also detects the encoding from raw bytes which turned out to be important.
- **Pydantic**. Every data model is pydantic. The Document model is the single source of truth for the schema and the JSON Schema file is generated from it (`uv run export-schema`) so they can't drift apart.
- **Structure**. Code is split into config (values only), models (data types only) and logic (fetching, parsing, transforming) following SOLID. If the site changes its markup only the site config file changes, and adding a new site is a config file + extractor + one registry entry.
- **Site quirks**. Every book description starts with a ~375 char teaser and then repeats the full text and ends with "...more" so without stripping it the word count doubles. About 1% of teasers differ in whitespace ("Six ,the" vs "Six , the") so the check ignores whitespace. The server doesnt send a charset so £ turns into Â£ unless the parser gets raw bytes. One category has a single book so listing pages are detected by the book card class instead of the "one `<article>`" rule.
- **Body vs metadata**. For a book body_text is only the description, price/rating/stock/category go to a typed BookMetadata model and the category also goes into tags. Embeddings get prose and filters get structured values.
- **Empty descriptions**. Some books have no description so they all share the same content hash. I keep them because the metadata is still useful but the crawler dedup has to skip empty bodies.
- **Language**. Only what the page declares in `<html lang>`. Simple heuristic but enough for this site.
- **Tests**. 61 tests running offline on saved html fixtures, including one that breaks the site selectors on purpose to check the generic fallback takes over.

Next step is link extraction and then the actual crawler.

### Crawler & Storage
With one page working the rest was wrapping it into a BFS loop and writing the results to files. `uv run scrape-site --start-url=https://books.toscrape.com/ --max-pages=100 --output=output.jsonl` now runs the whole pipeline.
- **Politeness**. A few async workers (2 by default) share one global rate limiter so every request, retries included, is at least 0.5s apart. Timeouts, network errors, 429 and 5xx are retried with exponential backoff, other 4xx fail right away and go to the failure log.
- **What gets saved**. Links are taken from the raw html before cleaning, otherwise nav and sidebar links would get lost. Listing pages are only followed for links and never saved. A page isn't saved if its canonical url or its (non empty) content was already saved this run, and redirect targets are marked as seen so they're not fetched twice. `--max-pages` counts saved documents, `--max-depth` is optional.
- **Limits**. Every run is bounded unless you explicitly ask otherwise. Besides `--max-pages` (default 100) there's `--max-fetches` (default 1000) which counts every visited url, saved or not. Without it a site full of listing pages or endless pagination would never save anything and never stop. Crawling everything has to be asked for with `--no-limit`, and the run summary says which limit stopped the run.
- **Re-runs**. Every run writes a completely new file instead of merging with the old one. The write is atomic (tmp file + `os.replace`) so a crash never leaves a half-written output, and a run with zero documents doesn't touch the old file. Since ids are hashes of normalized urls, running twice gives the same records and no duplicates. Failures go to a separate `output.failures.jsonl`.
- **Full run**. Crawled the whole site in ~10 minutes: 1194 pages fetched, all 1000 books saved, 194 listing pages followed, 0 failures, no url fetched twice. One thing I noticed is that some descriptions have glued words ("treetopDon't") but that's in the site's html itself, so I left it as is.

Next step is the README and the bonus tasks (url filters, analytics, Dockerfile).

### Breaking It On Purpose
Once everything worked on books.toscrape I wanted to see what happens when a site isn't so friendly, so I wrote a small local server that does nasty things on purpose and pointed the crawler at it. A few things broke and I fixed them:
- **Redirects**. httpx followed redirects anywhere, so a page on the site could redirect to another host (even localhost or 169.254.169.254) and the crawler would happily save whatever was there. Now redirects are followed by hand and only on the same host, anything else goes to the failure log and the target is never requested.
- **Huge or endless responses**. There was no size limit, a 76KB gzip response blew up to 1.1GB of memory. The timeout was also per read so a server sending a byte every second could hold a worker forever. Bodies are streamed now with a 5MB cap (`--max-page-bytes`) and the timeout covers the whole request.
- **Bad pages**. Binary files without a content type got saved as documents, a wrong charset turned "café" into "caf�" and control/bidi characters ended up in body_text. Pages without a content type have to look like html now, decoding falls back when the declared charset is wrong and invisible characters are stripped. Deeply nested html (50k divs) took 47s to clean and blocked the other workers, so text extraction is a single pass now and parsing runs in a thread.
- **Canonical links**. A page could say its canonical is some other url and its text would get saved under that url. Now if the canonical points somewhere else I fetch that page instead and save its own content.
- **Losing a run**. Ctrl-C or an output path that can't be written threw away the whole crawl at the very end. Paths are checked before crawling and on Ctrl-C whatever was saved gets written with stop_reason "interrupted".

Also fixed some smaller stuff: Retry-After is respected, a retry pauses all workers not just one, "Default" and "Add a comment" aren't used as tags anymore since they're placeholder categories, and output is sorted by url so two runs diff cleanly. Every case got a test, 187 now.

Next step is the README and building the Docker image.
