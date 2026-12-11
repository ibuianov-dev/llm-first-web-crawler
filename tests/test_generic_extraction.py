import pytest
from bs4 import BeautifulSoup

from src.models.fetch import FetchResult
from src.parsing.extraction import classify_page, extract_title, find_main_container
from src.parsing.parser import parse_page


def test_generic_page_uses_main_element_and_page_level_facts(generic_page: FetchResult) -> None:
    page = parse_page(generic_page)

    assert page.canonical_url == "https://example.com/articles/crawler/"
    assert page.language == "de"
    assert page.content.title == "Open Graph Title"
    assert page.content.extraction_method == "main_element"
    assert page.content.tags == ["crawling", "parsing", "AI"]
    assert page.content.metadata is None
    assert page.content.body_text == (
        "Heading\nFirst paragraph with entities & spaces.\nKey Value\nSecond\nline"
    )


@pytest.mark.parametrize(
    ("html", "expected_title"),
    [
        ('<meta property="og:title" content="OG"><h1>H1</h1><title>T | Site</title>', "OG"),
        ("<h1>Only heading</h1><title>T | Site</title>", "Only heading"),
        ("<h1>One</h1><h1>Two</h1><title>Page | Site</title>", "Page"),
        ("<p>no title at all</p>", None),
    ],
)
def test_title_fallback_order(html: str, expected_title: str | None) -> None:
    assert extract_title(BeautifulSoup(html, "lxml")) == expected_title


@pytest.mark.parametrize(
    ("html", "expected_method", "expected_type"),
    [
        ('<div role="main"><p>x</p></div>', "main_element", "page"),
        ("<article><p>x</p></article>", "single_article", "article"),
        ("<article>a</article><article>b</article>", "cleaned_body", "listing"),
        ('<div><p>x</p><ul class="pager"><li>next</li></ul></div>', "cleaned_body", "listing"),
        ('<meta property="og:type" content="article"><div>x</div>', "cleaned_body", "article"),
        ("<div><p>x</p></div>", "cleaned_body", "page"),
    ],
)
def test_container_and_classification(html: str, expected_method: str, expected_type: str) -> None:
    soup = BeautifulSoup(html, "lxml")
    _, method = find_main_container(soup)
    assert method == expected_method
    assert classify_page(soup, method) == expected_type


def test_canonical_url_on_another_site_is_ignored(generic_page: FetchResult) -> None:
    html = b'<html><head><link rel="canonical" href="https://other.com/x"></head></html>'
    page = parse_page(generic_page.model_copy(update={"content": html}))
    assert page.canonical_url == "https://example.com/articles/crawler/"


def test_invalid_language_is_dropped(generic_page: FetchResult) -> None:
    html = b'<html lang="english"><body><p>x</p></body></html>'
    assert parse_page(generic_page.model_copy(update={"content": html})).language is None


def test_malformed_canonical_url_falls_back_to_page_url(generic_page: FetchResult) -> None:
    html = b'<html><head><link rel="canonical" href="https://example.com:99999/x"></head></html>'
    page = parse_page(generic_page.model_copy(update={"content": html}))
    assert page.canonical_url == "https://example.com/articles/crawler/"


@pytest.mark.parametrize("declared_charset", ["utf-8", "not-a-real-charset"])
def test_charset_that_cannot_decode_the_page_is_ignored(
    generic_page: FetchResult, declared_charset: str
) -> None:
    latin1_html = "<html><body><main><p>café naïve £5</p></main></body></html>".encode("latin-1")
    page = parse_page(
        generic_page.model_copy(
            update={"content": latin1_html, "declared_charset": declared_charset}
        )
    )

    assert page.content.body_text == "café naïve £5"


def test_nul_bytes_are_removed_instead_of_becoming_replacement_characters(
    generic_page: FetchResult,
) -> None:
    html = b"<html><body><main><p>nul\x00here</p></main></body></html>"
    page = parse_page(generic_page.model_copy(update={"content": html}))

    assert page.content.body_text == "nulhere"
