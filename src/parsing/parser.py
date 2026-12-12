"""Turns fetched bytes into a ParsedPage: links, main content, canonical URL and language."""

import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, UnicodeDammit

from ..config.extraction import HTML_PARSER
from ..models.document import ISO_639_1_PATTERN
from ..models.fetch import FetchResult
from ..models.page import ParsedPage
from ..urls import normalize_url, try_normalize_url
from .extraction import extract_generic
from .sites import SITE_EXTRACTORS
from .text import attr, remove_invisible_characters

_CONTENT_LANGUAGE = re.compile("^content-language$", re.IGNORECASE)


def parse_page(fetched: FetchResult) -> ParsedPage:
    page_url = fetched.url_after_redirects
    soup = parse_html(fetched.content, fetched.declared_charset)
    # Links come from the whole page before cleaning: nav and sidebars hold most of them.
    links = extract_links(soup, page_url)
    site_extractor = SITE_EXTRACTORS.get(urlsplit(page_url).hostname or "")
    site_extraction = site_extractor(soup, page_url) if site_extractor else None
    # A site extractor returns None for pages it doesn't recognize; generic extraction runs.
    return ParsedPage(
        canonical_url=find_canonical_url(soup, page_url),
        language=declared_language(soup),
        content=site_extraction or extract_generic(soup),
        links=links,
    )


def extract_links(soup: BeautifulSoup, page_url: str) -> list[str]:
    base_url = _document_base_url(soup, page_url)
    hrefs = (attr(anchor, "href") for anchor in soup.find_all("a", href=True))
    links = (try_normalize_url(href, base_url=base_url) for href in hrefs if href)
    return list(dict.fromkeys(link for link in links if link))


def _document_base_url(soup: BeautifulSoup, page_url: str) -> str:
    base_href = attr(soup.find("base", href=True), "href")
    return urljoin(page_url, base_href) if base_href else page_url


def parse_html(raw_html: bytes, declared_charset: str | None) -> BeautifulSoup:
    # Try the HTTP charset strictly, then <meta charset>, then detection. books.toscrape.com
    # sends no charset, and decoding as Latin-1 would turn £ into Â£.
    trusted_charsets = [declared_charset] if declared_charset else []
    decoded = UnicodeDammit(raw_html, known_definite_encodings=trusted_charsets, is_html=True)
    # Removed before parsing because lxml turns NUL bytes into U+FFFD.
    markup = remove_invisible_characters(decoded.unicode_markup or "")
    return BeautifulSoup(markup, HTML_PARSER)


def find_canonical_url(soup: BeautifulSoup, page_url: str) -> str:
    url = normalize_url(page_url)
    href = attr(soup.find("link", rel="canonical"), "href")
    if not href:
        return url
    canonical = try_normalize_url(href, base_url=page_url)
    if canonical is None:
        return url
    # Only same-host canonicals are kept; the crawler decides whether to trust them.
    is_same_site = urlsplit(canonical).hostname == urlsplit(url).hostname
    return canonical if is_same_site else url


def declared_language(soup: BeautifulSoup) -> str | None:
    language_tag = attr(soup.html, "lang") or attr(
        soup.find("meta", attrs={"http-equiv": _CONTENT_LANGUAGE}), "content"
    )
    if not language_tag:
        return None
    primary_subtag = re.split(r"[-_]", language_tag.strip())[0].lower()
    return primary_subtag if re.fullmatch(ISO_639_1_PATTERN, primary_subtag) else None
