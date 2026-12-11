import asyncio

import httpx
import pytest

from src.config.settings import Settings
from src.fetching.fetcher import create_client, fetch_page
from src.models.fetch import FetchError, FetchResult

URL = "https://example.com/page"


def fetch_with(handler: httpx.MockTransport) -> FetchResult:
    async def run() -> FetchResult:
        async with create_client(Settings()) as client:
            client._transport = handler
            return await fetch_page(client, URL)

    return asyncio.run(run())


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
