import re

import pytest

from src.urls import is_crawlable, normalize_url, passes_url_filters, try_normalize_url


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
        ("https://example.com/?flag", "https://example.com/?flag"),
        ("https://example.com/?b=2&a=1&b=1", "https://example.com/?a=1&b=2&b=1"),
        ("https://example.com/?PHPSESSID=x&page=2", "https://example.com/?page=2"),
        ("https://example.com/a;jsessionid=AB12/b", "https://example.com/a/b"),
        ("https://example.com/%7Euser/%41", "https://example.com/~user/A"),
        ("https://example.com/a%2fb", "https://example.com/a%2Fb"),
        ("https://example.com/a b/café", "https://example.com/a%20b/caf%C3%A9"),
        ("https://example.com/%2E%2E/a", "https://example.com/a"),
        ("https://bücher.example/", "https://xn--bcher-kva.example/"),
        ("https://example.com./a", "https://example.com/a"),
        ("http://[::1]:8080/a", "http://[::1]:8080/a"),
        ("mailto:someone@example.com", "mailto:someone@example.com"),
    ],
)
def test_normalize_url(url: str, expected: str) -> None:
    assert normalize_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://Example.com/%7euser/café?b=1&utm_source=x&a=%2F",
        "http://[::1]/a/../b",
        "https://bücher.example/a b",
    ],
)
def test_normalizing_twice_changes_nothing(url: str) -> None:
    once = normalize_url(url)
    assert normalize_url(once) == once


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


HOST = "books.toscrape.com"


@pytest.mark.parametrize(
    "url",
    [
        "https://books.toscrape.com/",
        "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/",
        "https://books.toscrape.com/catalogue/category/books/crime_51/page-2.html",
        "http://books.toscrape.com/catalogue/the-search-for-wondla_123/",
    ],
)
def test_same_site_html_pages_are_crawlable(url: str) -> None:
    assert is_crawlable(url, HOST)


@pytest.mark.parametrize(
    "url",
    [
        "https://quotes.toscrape.com/",
        "https://sub.books.toscrape.com/",
        "mailto:someone@books.toscrape.com",
        "javascript:void(0)",
        "ftp://books.toscrape.com/file",
        "https://books.toscrape.com/media/cache/cover.jpg",
        "https://books.toscrape.com/static/oscar/css/styles.CSS",
        "https://books.toscrape.com/docs/manual.pdf",
        "https://books.toscrape.com/accounts/login/",
        "https://books.toscrape.com/basket/",
        "https://books.toscrape.com/search/?q=poetry",
        "https://books.toscrape.com/catalogue/?q=poetry",
        "https://books.toscrape.com/login.php",
    ],
)
def test_other_sites_assets_and_non_content_pages_are_not_crawlable(url: str) -> None:
    assert not is_crawlable(url, HOST)


def compiled(*patterns: str) -> list[re.Pattern[str]]:
    return [re.compile(pattern) for pattern in patterns]


@pytest.mark.parametrize(
    ("url", "include", "exclude", "expected"),
    [
        ("https://x.com/docs/a", (), (), True),
        ("https://x.com/docs/a", (r"/docs/",), (), True),
        ("https://x.com/blog/a", (r"/docs/",), (), False),
        ("https://x.com/blog/a", (r"/docs/", r"/blog/"), (), True),
        ("https://x.com/docs/old/a", (r"/docs/",), (r"/old/",), False),
        ("https://x.com/page-2.html", (), (r"page-\d+",), False),
    ],
)
def test_url_filters(
    url: str, include: tuple[str, ...], exclude: tuple[str, ...], expected: bool
) -> None:
    assert passes_url_filters(url, compiled(*include), compiled(*exclude)) is expected
