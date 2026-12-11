import asyncio
import gzip
import time
from collections.abc import AsyncIterator
from itertools import pairwise

import httpx
import pytest

from src.config.settings import Settings
from src.fetching.fetcher import RateLimiter, create_client, fetch_page, fetch_with_retries
from src.models.fetch import FetchError, FetchResult

URL = "https://example.com/page"
NO_WAITING = Settings(request_delay_seconds=0, backoff_base_seconds=0)


def fetch_with(transport: httpx.MockTransport, settings: Settings = NO_WAITING) -> FetchResult:
    async def run() -> FetchResult:
        async with create_client(settings, transport) as client:
            return await fetch_page(client, URL, settings)

    return asyncio.run(run())


def fetch_with_retries_from(
    responses: list[int | type[httpx.RequestError]],
    settings: Settings = NO_WAITING,
    headers: dict[str, str] | None = None,
) -> tuple[FetchResult | FetchError, int]:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        outcome = responses[min(calls, len(responses) - 1)]
        calls += 1
        if isinstance(outcome, int):
            response_headers = {"content-type": "text/html", **(headers or {})}
            return httpx.Response(outcome, headers=response_headers, content=b"ok")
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


def test_missing_content_type_is_accepted_when_the_body_looks_like_html() -> None:
    assert fetch_with(respond(200, content_type=None)).declared_charset is None


def test_missing_content_type_with_binary_body_is_not_html() -> None:
    with pytest.raises(FetchError) as error:
        fetch_with(respond(200, content_type=None, body=b"%PDF-1.4\x00\x01 binary"))
    assert error.value.error_type == "not_html"


def test_redirect_is_followed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/page":
            return httpx.Response(301, headers={"location": "https://example.com/moved"})
        return httpx.Response(200, headers={"content-type": "text/html"}, content=b"moved")

    assert (
        fetch_with(httpx.MockTransport(handler)).url_after_redirects == "https://example.com/moved"
    )


@pytest.mark.parametrize(
    "location", ["https://internal.example/admin", "http://169.254.169.254/", "ftp://example.com/"]
)
def test_redirect_off_the_host_is_refused_without_requesting_the_target(location: str) -> None:
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        if request.url.path == "/page":
            return httpx.Response(302, headers={"location": location})
        return httpx.Response(200, headers={"content-type": "text/html"}, content=b"<p>secret</p>")

    with pytest.raises(FetchError) as error:
        fetch_with(httpx.MockTransport(handler))

    assert error.value.error_type == "off_site_redirect"
    assert requested == [URL]


def test_redirect_loop_gives_up() -> None:
    loop = httpx.MockTransport(lambda request: httpx.Response(302, headers={"location": URL}))
    with pytest.raises(FetchError) as error:
        fetch_with(loop)
    assert error.value.error_type == "too_many_redirects"


def test_body_larger_than_the_limit_is_refused() -> None:
    settings = NO_WAITING.model_copy(update={"max_page_bytes": 1000})
    with pytest.raises(FetchError) as error:
        fetch_with(respond(200, body=b"<p>" + b"x" * 2000 + b"</p>"), settings)
    assert error.value.error_type == "too_large"


def test_compressed_body_is_limited_by_its_decompressed_size() -> None:
    bomb = gzip.compress(b"<p>" + b"word " * 1_000_000 + b"</p>")
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200, headers={"content-type": "text/html", "content-encoding": "gzip"}, content=bomb
        )
    )
    settings = NO_WAITING.model_copy(update={"max_page_bytes": 100_000})

    assert len(bomb) < settings.max_page_bytes
    with pytest.raises(FetchError) as error:
        fetch_with(transport, settings)
    assert error.value.error_type == "too_large"


def test_timeout_covers_a_body_that_never_finishes() -> None:
    async def drip() -> AsyncIterator[bytes]:
        yield b"<html><body><p>"
        while True:
            await asyncio.sleep(0.01)
            yield b"a "

    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, headers={"content-type": "text/html"}, content=drip())
    )
    settings = NO_WAITING.model_copy(update={"timeout_seconds": 0.2})

    started = time.monotonic()
    with pytest.raises(FetchError) as error:
        fetch_with(transport, settings)
    assert error.value.error_type == "timeout"
    assert time.monotonic() - started < 2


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
def test_transient_failures_are_retried(first_failure: int | type[httpx.RequestError]) -> None:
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


@pytest.mark.parametrize("error", [httpx.UnsupportedProtocol, httpx.LocalProtocolError])
def test_invalid_requests_are_not_retried(error: type[httpx.RequestError]) -> None:
    result, calls = fetch_with_retries_from([error, 200])

    assert isinstance(result, FetchError)
    assert result.error_type == "invalid_request"
    assert calls == 1


def test_retry_after_is_honored_by_pausing_every_request() -> None:
    settings = NO_WAITING.model_copy(update={"backoff_base_seconds": 0})
    started = time.monotonic()
    result, calls = fetch_with_retries_from([429, 200], settings, headers={"retry-after": "1"})

    assert isinstance(result, FetchResult)
    assert calls == 2
    assert time.monotonic() - started >= 0.9


def test_retry_after_beyond_the_backoff_cap_gives_up_instead_of_hammering() -> None:
    result, calls = fetch_with_retries_from([429, 200], headers={"retry-after": "3600"})

    assert isinstance(result, FetchError)
    assert result.status_code == 429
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


def test_rate_limiter_pause_delays_requests_already_waiting() -> None:
    async def run() -> float:
        limiter = RateLimiter(0)
        await limiter.wait()
        limiter.pause_for(0.2)
        started = time.monotonic()
        await limiter.wait()
        return time.monotonic() - started

    assert asyncio.run(run()) >= 0.18
