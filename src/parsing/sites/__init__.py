from collections.abc import Callable

from bs4 import BeautifulSoup

from ...config.sites import books_toscrape as books_config
from ...models.page import Extraction
from .books_toscrape import extract_books_toscrape

SiteExtractor = Callable[[BeautifulSoup, str], Extraction | None]

SITE_EXTRACTORS: dict[str, SiteExtractor] = {
    books_config.HOSTNAME: extract_books_toscrape,
}
