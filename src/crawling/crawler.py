"""BFS crawl of one host: decides what to fetch, what to save and when to stop."""

import asyncio
import logging
import re
from collections import Counter
from datetime import UTC, datetime
from operator import attrgetter
from urllib.parse import urlsplit

import httpx

from ..config.crawling import NOT_SAVED_CONTENT_TYPES, SEED_DEPTH
from ..config.settings import Settings
from ..fetching.fetcher import RateLimiter, fetch_with_retries
from ..models.crawl import (
    CrawlResult,
    CrawlStats,
    FailureRecord,
    FailureType,
    PageOutcome,
    QueuedUrl,
    StopReason,
)
from ..models.document import Document
from ..models.fetch import FetchError
from ..models.page import ParsedPage
from ..parsing.parser import parse_page
from ..transforming.transformer import build_document
from ..urls import is_crawlable, normalize_url, passes_url_filters, try_normalize_url

logger = logging.getLogger(__name__)


async def crawl(seed_url: str, settings: Settings, client: httpx.AsyncClient) -> CrawlResult:
    return await Crawler(seed_url, settings, client).run()


class Crawler:
    def __init__(self, seed_url: str, settings: Settings, client: httpx.AsyncClient) -> None:
        self._settings = settings
        self._client = client
        self._seed_url = normalize_url(seed_url)
        self._allowed_host = urlsplit(self._seed_url).hostname or ""
        self._include_patterns = [re.compile(pattern) for pattern in settings.include_patterns]
        self._exclude_patterns = [re.compile(pattern) for pattern in settings.exclude_patterns]
        self._rate_limiter = RateLimiter(settings.request_delay_seconds)
        self._frontier: asyncio.Queue[QueuedUrl] = asyncio.Queue()
        # Every URL queued or reached by a redirect, saved or not, so none is fetched twice.
        self._seen_urls: set[str] = set()
        self._saved_urls: set[str] = set()
        # Per run and in memory: if it were persisted, a re-run would skip every page.
        self._saved_content_hashes: set[str] = set()
        self._documents: list[Document] = []
        self._failures: list[FailureRecord] = []
        self._outcomes: Counter[PageOutcome] = Counter()
        self._fetches_started = 0
        self._urls_not_visited = 0

    async def run(self) -> CrawlResult:
        if self._settings.max_pages is None and self._settings.max_fetches is None:
            logger.warning(
                "no page or fetch limit: crawling every reachable page on %s", self._allowed_host
            )
        self._enqueue(self._seed_url, SEED_DEPTH)
        workers = [asyncio.create_task(self._work()) for _ in range(self._settings.concurrency)]
        try:
            await self._frontier.join()
        finally:
            for worker in workers:
                worker.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
        return self.result()

    def result(self, interrupted: bool = False) -> CrawlResult:
        return CrawlResult(
            documents=sorted(self._documents, key=attrgetter("url")),
            failures=sorted(self._failures, key=attrgetter("url")),
            stats=self._stats(interrupted),
        )

    @property
    def _page_limit_reached(self) -> bool:
        max_pages = self._settings.max_pages
        return max_pages is not None and len(self._documents) >= max_pages

    @property
    def _fetch_limit_reached(self) -> bool:
        max_fetches = self._settings.max_fetches
        return max_fetches is not None and self._fetches_started >= max_fetches

    def _stop_reason(self, interrupted: bool) -> StopReason:
        if interrupted:
            return "interrupted"
        if self._page_limit_reached:
            return "max_pages"
        if self._fetch_limit_reached:
            return "max_fetches"
        return "frontier_exhausted"

    async def _work(self) -> None:
        while True:
            queued = await self._frontier.get()
            try:
                # Past a limit, drain the queue without fetching so frontier.join() returns.
                # A fetch counts when it starts, so parallel workers can't overshoot the limit.
                if self._page_limit_reached or self._fetch_limit_reached:
                    self._urls_not_visited += 1
                else:
                    self._fetches_started += 1
                    await self._visit(queued)
            except Exception as exc:
                # A bug on one page becomes a failure record instead of ending the run.
                logger.exception("could not process %s", queued.url)
                self._record_failure(queued, "processing_error", str(exc) or type(exc).__name__)
            finally:
                self._frontier.task_done()

    async def _visit(self, queued: QueuedUrl) -> None:
        try:
            fetched = await fetch_with_retries(
                self._client, queued.url, self._settings, self._rate_limiter
            )
        except FetchError as error:
            logger.warning("giving up on %s", error)
            self._record_failure(
                queued, error.error_type, error.reason, error.status_code, error.attempts
            )
            return

        final_url = try_normalize_url(fetched.url_after_redirects) or queued.url
        # The redirect target is only known now; mark it seen so it isn't queued again.
        self._seen_urls.add(final_url)
        # Parsing is CPU-bound: a thread keeps a slow page from stalling the other workers.
        page = await asyncio.to_thread(parse_page, fetched)
        # Links are followed before deciding to save, so listings and duplicates still lead on.
        self._follow_links(page.links, queued.depth + 1)
        outcome = self._keep_if_new_content(page, fetched.fetched_at, queued, final_url)
        self._outcomes[outcome] += 1

    def _keep_if_new_content(
        self, page: ParsedPage, fetched_at: datetime, queued: QueuedUrl, final_url: str
    ) -> PageOutcome:
        if page.content.content_type in NOT_SAVED_CONTENT_TYPES:
            return "not_content"
        # A canonical link is trusted only to name this page. If it names another page we may
        # follow, fetch that page instead, so no page can publish its text under another
        # page's URL and id. Otherwise the canonical is ignored and the fetched URL is used.
        canonical_is_another_page = page.canonical_url not in (queued.url, final_url)
        if canonical_is_another_page and self._should_follow(page.canonical_url):
            logger.info("%s names %s as canonical, fetching that", final_url, page.canonical_url)
            self._enqueue(page.canonical_url, queued.depth)
            return "canonical_elsewhere"
        if canonical_is_another_page:
            page = page.model_copy(update={"canonical_url": final_url})
        if page.canonical_url in self._saved_urls:
            return "duplicate_url"
        document = build_document(page, fetched_at, queued.depth)
        # All empty bodies share one hash, so books without a description skip this check.
        has_body = bool(document.body_text)
        if has_body and document.content_hash in self._saved_content_hashes:
            logger.info("same content as an earlier page, skipping %s", document.url)
            return "duplicate_content"
        # Another worker may have saved the last allowed page while this one was parsed.
        if self._page_limit_reached:
            return "over_limit"

        self._saved_urls.add(document.url)
        if has_body:
            self._saved_content_hashes.add(document.content_hash)
        self._documents.append(document)
        logger.info(
            "saved %d/%s (depth %d) %s",
            len(self._documents),
            self._settings.max_pages or "unlimited",
            queued.depth,
            document.url,
        )
        return "saved"

    def _follow_links(self, links: list[str], depth: int) -> None:
        max_depth = self._settings.max_depth
        if max_depth is not None and depth > max_depth:
            return
        for link in links:
            if self._should_follow(link):
                self._enqueue(link, depth)

    def _should_follow(self, url: str) -> bool:
        return is_crawlable(url, self._allowed_host) and passes_url_filters(
            url, self._include_patterns, self._exclude_patterns
        )

    def _enqueue(self, url: str, depth: int) -> None:
        if url in self._seen_urls:
            return
        self._seen_urls.add(url)
        self._frontier.put_nowait(QueuedUrl(url=url, depth=depth))

    def _record_failure(
        self,
        queued: QueuedUrl,
        error_type: FailureType,
        message: str,
        status_code: int | None = None,
        attempts: int | None = None,
    ) -> None:
        self._outcomes["failed"] += 1
        self._failures.append(
            FailureRecord(
                url=queued.url,
                error_type=error_type,
                message=message,
                status_code=status_code,
                attempts=attempts,
                crawl_depth=queued.depth,
                failed_at=datetime.now(UTC),
            )
        )

    def _stats(self, interrupted: bool) -> CrawlStats:
        return CrawlStats(
            seed_url=self._seed_url,
            stop_reason=self._stop_reason(interrupted),
            urls_discovered=len(self._seen_urls),
            urls_not_visited=self._urls_not_visited,
            pages_fetched=sum(self._outcomes.values()) - self._outcomes["failed"],
            outcomes=dict(self._outcomes),
        )
