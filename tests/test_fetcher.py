import asyncio
import time
from itertools import pairwise

import httpx
import pytest

from src.config.settings import Settings
from src.fetching.fetcher import RateLimiter, create_client, fetch_page, fetch_with_retries
from src.models.fetch import FetchError, FetchResult

URL = "https://example.com/page"
NO_WAITING = Settings(request_delay_seconds=0, backoff_base_seconds=0)


def fetch_with(transport: httpx.MockTransport) -> FetchResult:
    async def run() -> FetchResult:
        async with create_client(Settings(), transport) as client:
            return await fetch_page(client, URL)

    return asyncio.run(run())


def fetch_with_retries_from(
    responses: list[int | type[Exception]], settings: Settings = NO_WAITING
) -> tuple[FetchResult | FetchError, int]:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        outcome = responses[min(calls, len(responses) - 1)]
        calls += 1
        if isinstance(outcome, int):
            return httpx.Response(outcome, headers={"content-type": "text/html"}, content=b"ok")
        raise outcome("simulated", request=request)

    async def run() -> FetchResult | FetchError:
        async with create_client(settings, httpx.MockTransport(handler)) as client:
            try:
                return await fetch_with_retries(client, URL, settings, RateLimiter(0))
            except FetchError as error:
                return error

    return asyncio.run(run()), calls


def respond(status: int, content_type: str | None = "text/html", body: bytes = b"<p>x</p>"):
    headers = {"content-type": content_type} if content_type else {}
    return httpx.MockTransport(
        lambda request: httpx.Response(status, headers=headers, content=body)
    )


def test_successful_fetch_returns_raw_bytes_and_charset() -> None:
    result = fetch_with(respond(200, "text/html; charset=utf-8"))

    assert result.url_after_redirects == URL
    assert result.content == b"<p>x</p>"
    assert result.declared_charset == "utf-8"


def test_missing_content_type_is_accepted() -> None:
    assert fetch_with(respond(200, content_type=None)).declared_charset is None


def test_redirect_is_followed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/page":
            return httpx.Response(301, headers={"location": "https://example.com/moved"})
        return httpx.Response(200, headers={"content-type": "text/html"}, content=b"moved")

    assert (
        fetch_with(httpx.MockTransport(handler)).url_after_redirects == "https://example.com/moved"
    )


@pytest.mark.parametrize(
    ("transport", "reason", "status"),
    [
        (respond(404), "HTTP 404", 404),
        (respond(503), "HTTP 503", 503),
        (respond(200, "image/jpeg"), "not HTML (image/jpeg)", 200),
    ],
)
def test_unusable_responses_raise_fetch_error(
    transport: httpx.MockTransport, reason: str, status: int
) -> None:
    with pytest.raises(FetchError) as error:
        fetch_with(transport)
    assert error.value.reason == reason
    assert error.value.status_code == status


def test_network_failures_raise_fetch_error() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(FetchError, match="timeout"):
        fetch_with(httpx.MockTransport(timeout))
    with pytest.raises(FetchError, match="network error"):
        fetch_with(httpx.MockTransport(refused))


@pytest.mark.parametrize("first_failure", [503, 500, 429, httpx.ReadTimeout, httpx.ConnectError])
def test_transient_failures_are_retried(first_failure: int | type[Exception]) -> None:
    result, calls = fetch_with_retries_from([first_failure, 200])

    assert isinstance(result, FetchResult)
    assert calls == 2


@pytest.mark.parametrize("status", [400, 403, 404, 410])
def test_client_errors_other_than_429_are_not_retried(status: int) -> None:
    result, calls = fetch_with_retries_from([status, 200])

    assert isinstance(result, FetchError)
    assert result.status_code == status
    assert result.attempts == 1
    assert calls == 1


def test_gives_up_after_max_attempts() -> None:
    settings = NO_WAITING.model_copy(update={"max_attempts": 4})
    result, calls = fetch_with_retries_from([503], settings)

    assert isinstance(result, FetchError)
    assert result.error_type == "http_error"
    assert result.attempts == 4
    assert calls == 4


def test_rate_limiter_spaces_requests_globally() -> None:
    interval = 0.05

    async def run() -> list[float]:
        limiter = RateLimiter(interval)
        started: list[float] = []

        async def request() -> None:
            await limiter.wait()
            started.append(time.monotonic())

        await asyncio.gather(*(request() for _ in range(4)))
        return started

    started = asyncio.run(run())
    gaps = [later - earlier for earlier, later in pairwise(started)]
    assert all(gap >= interval * 0.9 for gap in gaps)
