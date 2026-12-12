"""HTTP fetching with politeness, retries and safety limits. Knows nothing about HTML."""

import asyncio
import logging
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit

import httpx

from ..config.http import (
    ACCEPT_HEADER,
    BACKOFF_MULTIPLIER,
    FIRST_SERVER_ERROR_STATUS,
    HTML_MEDIA_TYPES,
    HTML_SNIFF_BYTES,
    MAX_BACKOFF_SECONDS,
    MAX_REDIRECTS,
    RETRYABLE_ERROR_TYPES,
    RETRYABLE_STATUS_CODES,
)
from ..config.settings import Settings
from ..config.urls import ALLOWED_SCHEMES
from ..models.fetch import FetchError, FetchResult

logger = logging.getLogger(__name__)


# One limiter is shared by all workers, so --delay spaces every request to the host,
# retries included. The lock is held while sleeping on purpose: requests leave one by one.
class RateLimiter:
    def __init__(self, min_interval_seconds: float) -> None:
        self._min_interval_seconds = min_interval_seconds
        self._next_request_at = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            while (wait_seconds := self._next_request_at - time.monotonic()) > 0:
                await asyncio.sleep(wait_seconds)
            self._next_request_at = time.monotonic() + self._min_interval_seconds

    # Used for backoff: delays the next request of every worker, not just the one that failed.
    def pause_for(self, seconds: float) -> None:
        self._next_request_at = max(self._next_request_at, time.monotonic() + seconds)


def create_client(
    settings: Settings, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=settings.timeout_seconds,
        # Redirects are followed by hand so every hop can be checked against the host.
        follow_redirects=False,
        headers={"User-Agent": settings.user_agent, "Accept": ACCEPT_HEADER},
        transport=transport,
    )


async def fetch_with_retries(
    client: httpx.AsyncClient, url: str, settings: Settings, rate_limiter: RateLimiter
) -> FetchResult:
    attempt = 0
    while True:
        attempt += 1
        await rate_limiter.wait()
        try:
            return await fetch_page(client, url, settings)
        except FetchError as error:
            error.attempts = attempt
            wait_seconds = _seconds_before_retry(error, attempt, settings)
            if wait_seconds is None:
                raise
            logger.warning(
                "%s (attempt %d/%d), pausing all requests for %.1fs",
                error,
                attempt,
                settings.max_attempts,
                wait_seconds,
            )
            rate_limiter.pause_for(wait_seconds)


async def fetch_page(client: httpx.AsyncClient, url: str, settings: Settings) -> FetchResult:
    try:
        # httpx times out per read; this deadline covers the whole attempt, redirects and body
        # included, so a server that drips bytes can't hold a worker.
        async with asyncio.timeout(settings.timeout_seconds):
            return await _fetch_following_same_host_redirects(client, url, settings.max_page_bytes)
    except (TimeoutError, httpx.TimeoutException) as exc:
        raise FetchError(url, "timeout", "timeout") from exc
    except (httpx.UnsupportedProtocol, httpx.LocalProtocolError, httpx.InvalidURL) as exc:
        raise FetchError(url, "invalid_request", f"invalid request ({type(exc).__name__})") from exc
    except httpx.HTTPError as exc:
        raise FetchError(url, "network_error", f"network error ({type(exc).__name__})") from exc


def is_retryable(error: FetchError) -> bool:
    if error.error_type in RETRYABLE_ERROR_TYPES:
        return True
    status = error.status_code
    return (
        error.error_type == "http_error"
        and status is not None
        and (status in RETRYABLE_STATUS_CODES or status >= FIRST_SERVER_ERROR_STATUS)
    )


async def _fetch_following_same_host_redirects(
    client: httpx.AsyncClient, url: str, max_bytes: int
) -> FetchResult:
    current_url = url
    for _ in range(MAX_REDIRECTS + 1):
        async with client.stream("GET", current_url) as response:
            logger.debug("GET %s -> %d", current_url, response.status_code)
            if not response.is_redirect:
                return await _read_page(url, response, max_bytes)
            current_url = _same_host_redirect_target(url, response)
    raise FetchError(url, "too_many_redirects", f"more than {MAX_REDIRECTS} redirects")


def _same_host_redirect_target(requested_url: str, response: httpx.Response) -> str:
    target = urljoin(str(response.url), response.headers["location"])
    target_parts = urlsplit(target)
    stays_on_host = target_parts.hostname == urlsplit(requested_url).hostname
    if target_parts.scheme not in ALLOWED_SCHEMES or not stays_on_host:
        raise FetchError(
            requested_url,
            "off_site_redirect",
            f"redirects off the site to {target}",
            response.status_code,
        )
    return target


async def _read_page(requested_url: str, response: httpx.Response, max_bytes: int) -> FetchResult:
    status = response.status_code
    if response.is_error:
        raise FetchError(
            requested_url,
            "http_error",
            f"HTTP {status}",
            status,
            retry_after_seconds=_retry_after_seconds(response),
        )

    media_type = _media_type(response)
    if _is_explicitly_not_html(media_type):
        raise FetchError(requested_url, "not_html", f"not HTML ({media_type})", status)

    content = await _read_at_most(requested_url, response, max_bytes)
    if not media_type and not _looks_like_html(content):
        raise FetchError(requested_url, "not_html", "not HTML (no content type, no markup)", status)

    return FetchResult(
        requested_url=requested_url,
        url_after_redirects=str(response.url),
        status_code=status,
        content=content,
        declared_charset=response.charset_encoding,
        fetched_at=datetime.now(UTC),
    )


async def _read_at_most(requested_url: str, response: httpx.Response, max_bytes: int) -> bytes:
    too_large = FetchError(
        requested_url, "too_large", f"larger than {max_bytes} bytes", response.status_code
    )
    declared_length = response.headers.get("content-length", "")
    if declared_length.isdigit() and int(declared_length) > max_bytes:
        raise too_large

    # aiter_bytes yields decompressed bytes, so a gzip bomb is stopped once it expands.
    chunks: list[bytes] = []
    size = 0
    async for chunk in response.aiter_bytes():
        size += len(chunk)
        if size > max_bytes:
            raise too_large
        chunks.append(chunk)
    return b"".join(chunks)


def _seconds_before_retry(error: FetchError, attempt: int, settings: Settings) -> float | None:
    if attempt >= settings.max_attempts or not is_retryable(error):
        return None
    backoff_seconds = _backoff_seconds(attempt, settings.backoff_base_seconds)
    requested_wait = error.retry_after_seconds
    if requested_wait is None:
        return backoff_seconds
    # Retrying earlier than the server asks is impolite, and a long pause would stall every
    # worker, so a URL that asks for more than the cap is given up.
    if requested_wait > MAX_BACKOFF_SECONDS:
        logger.warning(
            "%s asks to wait %.0fs, longer than the %.0fs cap; giving up",
            error,
            requested_wait,
            MAX_BACKOFF_SECONDS,
        )
        return None
    return max(backoff_seconds, requested_wait)


def _backoff_seconds(attempt: int, base_seconds: float) -> float:
    return min(base_seconds * BACKOFF_MULTIPLIER ** (attempt - 1), MAX_BACKOFF_SECONDS)


def _retry_after_seconds(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after", "").strip()
    if not value:
        return None
    if value.isdigit():
        return float(value)
    try:
        retry_at = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=UTC)
    return max((retry_at - datetime.now(UTC)).total_seconds(), 0.0)


def _media_type(response: httpx.Response) -> str:
    content_type = response.headers.get("content-type", "")
    return content_type.split(";")[0].strip().lower()


def _is_explicitly_not_html(media_type: str) -> bool:
    return bool(media_type) and media_type not in HTML_MEDIA_TYPES


# Used when there is no content type: binary files must not reach the HTML parser.
def _looks_like_html(content: bytes) -> bool:
    start = content[:HTML_SNIFF_BYTES]
    return b"\x00" not in start and b"<" in start
