import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from ..config.extraction import HTML_PARSER
from ..models.document import ISO_639_1_PATTERN
from ..models.fetch import FetchResult
from ..models.page import ParsedPage
from ..urls import normalize_url, try_normalize_url
from .extraction import extract_generic
from .sites import SITE_EXTRACTORS
from .text import attr

_CONTENT_LANGUAGE = re.compile("^content-language$", re.IGNORECASE)


def parse_page(fetched: FetchResult) -> ParsedPage:
    page_url = fetched.url_after_redirects
    soup = parse_html(fetched.content, fetched.declared_charset)
    site_extractor = SITE_EXTRACTORS.get(urlsplit(page_url).hostname or "")
    site_extraction = site_extractor(soup, page_url) if site_extractor else None
    return ParsedPage(
        canonical_url=find_canonical_url(soup, page_url),
        language=declared_language(soup),
        content=site_extraction or extract_generic(soup),
    )


def parse_html(raw_html: bytes, declared_charset: str | None) -> BeautifulSoup:
    return BeautifulSoup(raw_html, HTML_PARSER, from_encoding=declared_charset)


def find_canonical_url(soup: BeautifulSoup, page_url: str) -> str:
    url = normalize_url(page_url)
    href = attr(soup.find("link", rel="canonical"), "href")
    if not href:
        return url
    canonical = try_normalize_url(href, base_url=page_url)
    if canonical is None:
        return url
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
