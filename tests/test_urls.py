import pytest

from src.urls import normalize_url, try_normalize_url


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("HTTPS://Example.COM:443/a", "https://example.com/a"),
        ("http://example.com:80/a", "http://example.com/a"),
        ("https://example.com:8080/a", "https://example.com:8080/a"),
        ("https://example.com", "https://example.com/"),
        ("https://example.com/a#section", "https://example.com/a"),
        ("https://example.com/a/./b/../c", "https://example.com/a/c"),
        ("https://example.com/../..", "https://example.com/"),
        ("https://example.com/dir/index.html", "https://example.com/dir/"),
        ("https://example.com/index.htm", "https://example.com/"),
        ("https://example.com/?b=2&a=1", "https://example.com/?a=1&b=2"),
        ("https://example.com/?utm_source=x&UTM_MEDIUM=y&gclid=z&q=1", "https://example.com/?q=1"),
        ("https://example.com/?empty=", "https://example.com/?empty="),
    ],
)
def test_normalize_url(url: str, expected: str) -> None:
    assert normalize_url(url) == expected


def test_relative_url_is_resolved_against_base() -> None:
    base = "https://books.toscrape.com/catalogue/category/books/crime_51/index.html"
    assert (
        normalize_url("../../../the-long-shadow_988/index.html", base_url=base)
        == "https://books.toscrape.com/catalogue/the-long-shadow_988/"
    )


def test_spellings_of_the_same_page_normalize_identically() -> None:
    spellings = [
        "https://books.toscrape.com/index.html",
        "HTTPS://BOOKS.TOSCRAPE.COM/",
        "https://books.toscrape.com:443/catalogue/../index.html#top",
    ]
    assert len({normalize_url(url) for url in spellings}) == 1


@pytest.mark.parametrize("url", ["http://x.com:abc/", "http://x.com:99999/", "http://[::1/"])
def test_malformed_urls_raise_value_error_or_return_none(url: str) -> None:
    with pytest.raises(ValueError):
        normalize_url(url)
    assert try_normalize_url(url) is None


def test_try_normalize_url_normalizes_valid_urls() -> None:
    assert try_normalize_url("../a/index.html", base_url="https://x.com/b/c") == "https://x.com/a/"
