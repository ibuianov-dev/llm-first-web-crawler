import asyncio

import httpx
import pytest

from src.config.settings import Settings
from src.crawling import crawler
from src.crawling.crawler import crawl
from src.fetching.fetcher import create_client
from src.models.crawl import CrawlResult

SEED = "https://example.com/"
FAST = Settings(request_delay_seconds=0, backoff_base_seconds=0, max_attempts=2)


def listing(*hrefs: str) -> str:
    cards = "".join(f'<article><a href="{href}">{href}</a></article>' for href in hrefs)
    return f"<html><body>{cards}</body></html>"


def content(text: str, *hrefs: str) -> str:
    anchors = "".join(f'<a href="{href}">{href}</a>' for href in hrefs)
    return f'<html lang="en"><body><nav>{anchors}</nav><main><p>{text}</p></main></body></html>'


SITE = {
    "/": listing("/a", "/b", "/old-a", "/broken", "/flaky"),
    "/a": content(
        "Alpha page",
        "/a#section",
        "/c",
        "https://other.com/",
        "mailto:x@example.com",
        "/login",
        "/cover.png",
    ),
    "/b": content("Bravo page", "/empty-1", "/empty-2"),
    "/c": content("Bravo page", "/d"),
    "/d": content("Delta page"),
    "/empty-1": content(""),
    "/empty-2": content(""),
    "/flaky": content("Flaky page"),
}


class FakeSite:
    def __init__(self) -> None:
        self.requests: list[str] = []
        self._flaky_calls = 0

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.requests.append(path)
        if path == "/old-a":
            return httpx.Response(301, headers={"location": "/a"})
        if path == "/flaky":
            self._flaky_calls += 1
            if self._flaky_calls == 1:
                return httpx.Response(503)
        if path not in SITE:
            return httpx.Response(404)
        return httpx.Response(200, headers={"content-type": "text/html"}, text=SITE[path])


def run_crawl(site: FakeSite, settings: Settings = FAST) -> CrawlResult:
    async def run() -> CrawlResult:
        async with create_client(settings, httpx.MockTransport(site.handle)) as client:
            return await crawl(SEED, settings, client)

    return asyncio.run(run())


def saved_paths(result: CrawlResult) -> set[str]:
    return {document.url.removeprefix("https://example.com") for document in result.documents}


@pytest.mark.parametrize("concurrency", [1, 3])
def test_crawl_saves_each_content_page_once(concurrency: int) -> None:
    site = FakeSite()
    result = run_crawl(site, FAST.model_copy(update={"concurrency": concurrency}))

    assert saved_paths(result) in (
        {"/a", "/b", "/d", "/empty-1", "/empty-2", "/flaky"},
        {"/a", "/c", "/d", "/empty-1", "/empty-2", "/flaky"},
    )
    assert len({document.id for document in result.documents}) == len(result.documents)
    assert result.stats.outcomes["not_content"] == 1
    assert result.stats.outcomes["duplicate_url"] == 1
    assert result.stats.outcomes["duplicate_content"] == 1


def test_crawl_stays_on_site_and_never_requests_a_url_twice() -> None:
    site = FakeSite()
    run_crawl(site)

    retried_or_reached_by_redirect = {"/flaky", "/a"}
    requested_once = [path for path in site.requests if path not in retried_or_reached_by_redirect]
    assert len(requested_once) == len(set(requested_once))
    assert "/login" not in site.requests
    assert "/cover.png" not in site.requests


def test_failures_are_recorded_without_stopping_the_crawl() -> None:
    result = run_crawl(FakeSite())

    [failure] = result.failures
    assert failure.url == "https://example.com/broken"
    assert failure.error_type == "http_error"
    assert failure.status_code == 404
    assert failure.attempts == 1
    assert failure.crawl_depth == 1
    assert "/flaky" in saved_paths(result)


def test_empty_bodies_are_not_treated_as_duplicates_of_each_other() -> None:
    assert {"/empty-1", "/empty-2"} <= saved_paths(run_crawl(FakeSite()))


def test_max_pages_counts_saved_documents() -> None:
    site = FakeSite()
    result = run_crawl(site, FAST.model_copy(update={"max_pages": 2}))

    assert len(result.documents) == 2
    assert "/d" not in site.requests
    assert result.stats.urls_not_visited > 0


def test_max_depth_stops_following_links() -> None:
    result = run_crawl(FakeSite(), FAST.model_copy(update={"max_depth": 1}))

    assert all(document.crawl_depth <= 1 for document in result.documents)
    assert saved_paths(result) == {"/a", "/b", "/flaky"}


def test_crawl_depth_is_the_bfs_distance_from_the_seed() -> None:
    depths = {
        document.url.removeprefix("https://example.com"): document.crawl_depth
        for document in run_crawl(FakeSite()).documents
    }
    assert depths["/a"] == 1
    assert depths["/empty-1"] == 2
    assert depths["/d"] == 3


def test_unexpected_processing_error_is_recorded_and_crawl_continues(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_parse_page = crawler.parse_page

    def parse_page_failing_on_b(fetched):
        if fetched.url_after_redirects.endswith("/b"):
            raise RuntimeError("parser bug")
        return real_parse_page(fetched)

    monkeypatch.setattr(crawler, "parse_page", parse_page_failing_on_b)
    result = run_crawl(FakeSite())

    processing_failures = [f for f in result.failures if f.error_type == "processing_error"]
    assert [f.url for f in processing_failures] == ["https://example.com/b"]
    assert processing_failures[0].attempts is None
    assert "/a" in saved_paths(result)


def test_max_fetches_bounds_the_crawl_even_when_nothing_is_saved() -> None:
    site = FakeSite()
    result = run_crawl(site, FAST.model_copy(update={"max_fetches": 3}))

    visited = result.stats.pages_fetched + result.stats.outcomes.get("failed", 0)
    assert visited == 3
    assert result.stats.stop_reason == "max_fetches"
    assert result.stats.urls_not_visited > 0


def test_stop_reason_names_the_page_limit() -> None:
    result = run_crawl(FakeSite(), FAST.model_copy(update={"max_pages": 2}))
    assert result.stats.stop_reason == "max_pages"


def test_unlimited_crawl_must_be_requested_and_visits_everything() -> None:
    assert Settings().max_pages is not None
    assert Settings().max_fetches is not None

    unlimited = FAST.model_copy(update={"max_pages": None, "max_fetches": None})
    result = run_crawl(FakeSite(), unlimited)

    assert result.stats.stop_reason == "frontier_exhausted"
    assert result.stats.urls_not_visited == 0
    assert len(result.documents) == 6


def test_include_and_exclude_filters_limit_what_is_followed() -> None:
    site = FakeSite()
    filtered = FAST.model_copy(
        update={"include_patterns": (r"/a$", r"/b$", r"/empty"), "exclude_patterns": (r"-2$",)}
    )
    result = run_crawl(site, filtered)

    assert saved_paths(result) == {"/a", "/b", "/empty-1"}
    assert site.requests[0] == "/"
    assert "/c" not in site.requests


def crawl_pages(pages: dict[str, str | httpx.Response], settings: Settings = FAST) -> CrawlResult:
    def handle(request: httpx.Request) -> httpx.Response:
        page = pages.get(request.url.path)
        if isinstance(page, httpx.Response):
            return page
        if page is None:
            return httpx.Response(404)
        return httpx.Response(200, headers={"content-type": "text/html"}, text=page)

    async def run() -> CrawlResult:
        async with create_client(settings, httpx.MockTransport(handle)) as client:
            return await crawl(SEED, settings, client)

    return asyncio.run(run())


def with_canonical(text: str, canonical: str) -> str:
    return (
        f'<html><head><link rel="canonical" href="{canonical}"></head>'
        f"<body><main><p>{text}</p></main></body></html>"
    )


def test_page_cannot_claim_another_pages_identity_through_its_canonical_link() -> None:
    result = crawl_pages(
        {
            "/": listing("/impostor", "/missing"),
            "/impostor": with_canonical("impostor text", "/victim"),
            "/victim": content("the real victim text"),
        }
    )

    [document] = result.documents
    assert document.url == "https://example.com/victim"
    assert document.body_text == "the real victim text"
    assert result.stats.outcomes["canonical_elsewhere"] == 1


def test_canonical_pointing_to_an_uncrawlable_url_is_ignored() -> None:
    result = crawl_pages(
        {"/": listing("/a", "/missing"), "/a": with_canonical("alpha text", "/login")}
    )

    [document] = result.documents
    assert document.url == "https://example.com/a"


def test_redirect_off_the_site_is_a_failure_not_a_document() -> None:
    result = crawl_pages(
        {
            "/": listing("/leak", "/a"),
            "/leak": httpx.Response(302, headers={"location": "http://169.254.169.254/"}),
            "/a": content("alpha text"),
        }
    )

    assert saved_paths(result) == {"/a"}
    [failure] = result.failures
    assert failure.error_type == "off_site_redirect"


def test_documents_and_failures_are_sorted_by_url() -> None:
    result = run_crawl(FakeSite(), FAST.model_copy(update={"concurrency": 3}))

    urls = [document.url for document in result.documents]
    assert urls == sorted(urls)
