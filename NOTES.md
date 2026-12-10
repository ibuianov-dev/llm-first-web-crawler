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

