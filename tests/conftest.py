from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.models.fetch import FetchResult

FIXTURES = Path(__file__).parent / "fixtures"
BOOK_URL = "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"
BOOK_WITHOUT_DESCRIPTION_URL = (
    "https://books.toscrape.com/catalogue/"
    "alice-in-wonderland-alices-adventures-in-wonderland-1_5/index.html"
)
BOOK_WITH_UNEVEN_TEASER_URL = (
    "https://books.toscrape.com/catalogue/"
    "thomas-jefferson-and-the-tripoli-pirates-the-forgotten-war-that-changed-american-history_867/"
)
CATEGORY_URL = "https://books.toscrape.com/catalogue/category/books/crime_51/index.html"
GENERIC_URL = "https://example.com/articles/crawler/"


def make_fetch_result(fixture_name: str, url: str) -> FetchResult:
    return FetchResult(
        requested_url=url,
        url_after_redirects=url,
        status_code=200,
        content=(FIXTURES / fixture_name).read_bytes(),
        declared_charset=None,
        fetched_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


@pytest.fixture
def book_page() -> FetchResult:
    return make_fetch_result("book_a_light_in_the_attic.html", BOOK_URL)


@pytest.fixture
def book_without_description_page() -> FetchResult:
    return make_fetch_result("book_without_description.html", BOOK_WITHOUT_DESCRIPTION_URL)


@pytest.fixture
def category_page() -> FetchResult:
    return make_fetch_result("category_crime.html", CATEGORY_URL)


@pytest.fixture
def generic_page() -> FetchResult:
    return make_fetch_result("generic_article.html", GENERIC_URL)
