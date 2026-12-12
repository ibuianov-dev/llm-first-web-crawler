"""Generic extraction for pages without a site extractor: main container, title, page type."""

from bs4 import BeautifulSoup, Tag

from ..config.extraction import (
    KEYWORDS_SEPARATOR,
    MAIN_CONTAINER_SELECTORS,
    METHOD_CLEANED_BODY,
    METHOD_MAIN_ELEMENT,
    METHOD_SINGLE_ARTICLE,
    PAGINATION_SELECTOR,
    TITLE_SITE_NAME_SEPARATOR,
)
from ..models.document import ContentType
from ..models.page import Extraction
from .text import attr, collapse_whitespace, html_to_text, node_text


def extract_generic(soup: BeautifulSoup) -> Extraction:
    container, method = find_main_container(soup)
    return Extraction(
        title=extract_title(soup),
        body_text=html_to_text(container),
        content_type=classify_page(soup, method),
        extraction_method=method,
        tags=extract_keywords(soup),
        metadata=None,
    )


def extract_title(soup: BeautifulSoup) -> str | None:
    return _open_graph_title(soup) or _only_heading(soup) or _title_without_site_name(soup)


def extract_keywords(soup: BeautifulSoup) -> list[str]:
    keywords = attr(soup.find("meta", attrs={"name": "keywords"}), "content") or ""
    return [tag for keyword in keywords.split(KEYWORDS_SEPARATOR) if (tag := keyword.strip())]


# Fallback chain: an explicit main region, then a single <article>, then the whole body
# (html_to_text drops nav, header, footer, scripts and similar noise from it).
def find_main_container(soup: BeautifulSoup) -> tuple[Tag, str]:
    for selector in MAIN_CONTAINER_SELECTORS:
        if container := soup.select_one(selector):
            return container, METHOD_MAIN_ELEMENT
    articles = soup.find_all("article")
    if len(articles) == 1:
        return articles[0], METHOD_SINGLE_ARTICLE
    return soup.body or soup, METHOD_CLEANED_BODY


def classify_page(soup: BeautifulSoup, container_method: str) -> ContentType:
    open_graph_type = attr(soup.find("meta", property="og:type"), "content")
    if container_method == METHOD_SINGLE_ARTICLE or open_graph_type == "article":
        return "article"
    # Several <article>s or a pager usually mean a list of items rather than one item.
    has_several_articles = len(soup.find_all("article")) > 1
    if has_several_articles or soup.select_one(PAGINATION_SELECTOR):
        return "listing"
    return "page"


def _open_graph_title(soup: BeautifulSoup) -> str | None:
    content = attr(soup.find("meta", property="og:title"), "content")
    return collapse_whitespace(content or "") or None


def _only_heading(soup: BeautifulSoup) -> str | None:
    headings = soup.find_all("h1")
    return node_text(headings[0]) if len(headings) == 1 else None


def _title_without_site_name(soup: BeautifulSoup) -> str | None:
    title = node_text(soup.title)
    if title is None:
        return None
    return title.split(TITLE_SITE_NAME_SEPARATOR)[0].strip() or None
