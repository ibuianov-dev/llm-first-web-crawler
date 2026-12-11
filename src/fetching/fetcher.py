import logging
from datetime import UTC, datetime

import httpx

from ..config.http import ACCEPT_HEADER, FOLLOW_REDIRECTS, HTML_MEDIA_TYPES
from ..config.settings import Settings
from ..models.fetch import FetchError, FetchResult

logger = logging.getLogger(__name__)


def create_client(settings: Settings) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=settings.timeout_seconds,
        follow_redirects=FOLLOW_REDIRECTS,
        headers={"User-Agent": settings.user_agent, "Accept": ACCEPT_HEADER},
    )


async def fetch_page(client: httpx.AsyncClient, url: str) -> FetchResult:
    try:
        response = await client.get(url)
    except httpx.TimeoutException as exc:
        raise FetchError(url, "timeout") from exc
    except httpx.HTTPError as exc:
        raise FetchError(url, f"network error ({type(exc).__name__})") from exc

    logger.info("GET %s -> %d", url, response.status_code)
    if response.is_error:
        raise FetchError(url, f"HTTP {response.status_code}", response.status_code)

    media_type = _media_type(response)
    if _is_explicitly_not_html(media_type):
        raise FetchError(url, f"not HTML ({media_type})", response.status_code)

    return FetchResult(
        requested_url=url,
        url_after_redirects=str(response.url),
        status_code=response.status_code,
        content=response.content,
        declared_charset=response.charset_encoding,
        fetched_at=datetime.now(UTC),
    )


def _media_type(response: httpx.Response) -> str:
    content_type = response.headers.get("content-type", "")
    return content_type.split(";")[0].strip().lower()


def _is_explicitly_not_html(media_type: str) -> bool:
    return bool(media_type) and media_type not in HTML_MEDIA_TYPES
