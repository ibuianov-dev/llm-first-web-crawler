from bs4 import BeautifulSoup

from src.models.fetch import FetchResult
from src.parsing.parser import extract_links, parse_page
from tests.conftest import CATEGORY_URL


def soup_of(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def test_links_are_resolved_normalized_and_deduplicated() -> None:
    html = """
        <a href="../b/index.html#top">b</a>
        <a href="/b/">b again</a>
        <a href="https://Other.com/x?utm_source=feed">other</a>
        <a href="">empty</a>
        <a>no href</a>
        <a href="http://bad.com:99999/">bad port</a>
    """
    links = extract_links(soup_of(html), "https://example.com/a/page.html")

    assert links == ["https://example.com/b/", "https://other.com/x"]


def test_base_element_changes_how_relative_links_resolve() -> None:
    html = '<head><base href="/docs/"></head><body><a href="intro.html">x</a></body>'
    assert extract_links(soup_of(html), "https://example.com/a/b") == [
        "https://example.com/docs/intro.html"
    ]


def test_listing_page_links_include_navigation_and_books(category_page: FetchResult) -> None:
    links = parse_page(category_page).links

    assert "https://books.toscrape.com/" in links
    assert "https://books.toscrape.com/catalogue/category/books/travel_2/" in links
    assert (
        "https://books.toscrape.com/catalogue/"
        "the-long-shadow-of-small-ghosts-murder-and-memory-in-an-american-city_848/"
    ) in links
    assert CATEGORY_URL.removesuffix("index.html") in links
