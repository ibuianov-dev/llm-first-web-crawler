import asyncio
import logging
import time
from datetime import UTC, datetime

import httpx

from ..config.http import (
    ACCEPT_HEADER,
    BACKOFF_MULTIPLIER,
    FIRST_SERVER_ERROR_STATUS,
    FOLLOW_REDIRECTS,
    HTML_MEDIA_TYPES,
    MAX_BACKOFF_SECONDS,
    RETRYABLE_ERROR_TYPES,
    RETRYABLE_STATUS_CODES,
)
from ..config.settings import Settings
from ..models.fetch import FetchError, FetchResult

logger = logging.getLogger(__name__)


class RateLimiter:
    def __init__(self, min_interval_seconds: float) -> None:
        self._min_interval_seconds = min_interval_seconds
        self._next_request_at = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            wait_seconds = self._next_request_at - time.monotonic()
            if wait_seconds > 0:
                await asyncio.sleep(wait_seconds)
            self._next_request_at = time.monotonic() + self._min_interval_seconds


def create_client(
    settings: Settings, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=settings.timeout_seconds,
        follow_redirects=FOLLOW_REDIRECTS,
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
            return await fetch_page(client, url)
        except FetchError as error:
            error.attempts = attempt
            if attempt == settings.max_attempts or not is_retryable(error):
                raise
            backoff_seconds = _backoff_seconds(attempt, settings.backoff_base_seconds)
            logger.warning(
                "%s (attempt %d/%d), retrying in %.1fs",
                error,
                attempt,
                settings.max_attempts,
                backoff_seconds,
            )
            await asyncio.sleep(backoff_seconds)


async def fetch_page(client: httpx.AsyncClient, url: str) -> FetchResult:
    try:
        response = await client.get(url)
    except httpx.TimeoutException as exc:
        raise FetchError(url, "timeout", "timeout") from exc
    except httpx.HTTPError as exc:
        raise FetchError(url, "network_error", f"network error ({type(exc).__name__})") from exc

    logger.debug("GET %s -> %d", url, response.status_code)
    if response.is_error:
        raise FetchError(url, "http_error", f"HTTP {response.status_code}", response.status_code)

    media_type = _media_type(response)
    if _is_explicitly_not_html(media_type):
        raise FetchError(url, "not_html", f"not HTML ({media_type})", response.status_code)

    return FetchResult(
        requested_url=url,
        url_after_redirects=str(response.url),
        status_code=response.status_code,
        content=response.content,
        declared_charset=response.charset_encoding,
        fetched_at=datetime.now(UTC),
    )


def is_retryable(error: FetchError) -> bool:
    if error.error_type in RETRYABLE_ERROR_TYPES:
        return True
    status = error.status_code
    return (
        error.error_type == "http_error"
        and status is not None
        and (status in RETRYABLE_STATUS_CODES or status >= FIRST_SERVER_ERROR_STATUS)
    )


def _backoff_seconds(attempt: int, base_seconds: float) -> float:
    return min(base_seconds * BACKOFF_MULTIPLIER ** (attempt - 1), MAX_BACKOFF_SECONDS)


def _media_type(response: httpx.Response) -> str:
    content_type = response.headers.get("content-type", "")
    return content_type.split(";")[0].strip().lower()


def _is_explicitly_not_html(media_type: str) -> bool:
    return bool(media_type) and media_type not in HTML_MEDIA_TYPES
