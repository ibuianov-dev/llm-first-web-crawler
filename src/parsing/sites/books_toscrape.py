"""Extraction for books.toscrape.com. Selectors and labels live in config/sites/books_toscrape.py."""

import re

from bs4 import BeautifulSoup, Tag

from ...config.sites import books_toscrape as cfg
from ...models.metadata import BookMetadata
from ...models.page import Extraction
from ...urls import try_normalize_url
from ..extraction import extract_title
from ..text import attr, collapse_whitespace, html_to_text, node_text, remove_repeated_teaser


def extract_books_toscrape(soup: BeautifulSoup, page_url: str) -> Extraction | None:
    if product := soup.select_one(cfg.PRODUCT_PAGE_SELECTOR):
        return _extract_book(soup, product, page_url)
    # Listings are recognized here: a category with a single book card would otherwise look
    # like a single article to the generic classifier.
    if soup.select_one(cfg.LISTING_CARD_SELECTOR):
        return _extract_listing(soup)
    return None


def _extract_listing(soup: BeautifulSoup) -> Extraction:
    container = soup.select_one(cfg.LISTING_CONTAINER_SELECTOR) or soup.body or soup
    return Extraction(
        title=extract_title(soup),
        body_text=html_to_text(container),
        content_type="listing",
        extraction_method=cfg.EXTRACTION_METHOD,
        tags=[],
        metadata=None,
    )


# body_text is the description only. Price, rating and stock go to typed metadata, so
# embeddings see prose and filters see numbers.
def _extract_book(soup: BeautifulSoup, product: Tag, page_url: str) -> Extraction:
    # The product table is the main source; the visible price and stock line are fallbacks.
    product_info = _product_information(product)
    price = product_info.get(cfg.PRODUCT_INFO_PRICE_INCL_TAX) or node_text(
        product.select_one(cfg.PRICE_SELECTOR)
    )
    availability = product_info.get(cfg.PRODUCT_INFO_AVAILABILITY) or node_text(
        product.select_one(cfg.AVAILABILITY_SELECTOR)
    )
    image_src = attr(product.select_one(cfg.IMAGE_SELECTOR), "src")
    category = _category(soup)

    return Extraction(
        title=node_text(product.select_one(cfg.TITLE_SELECTOR)) or extract_title(soup),
        body_text=_book_description(product),
        content_type="product_page",
        extraction_method=cfg.EXTRACTION_METHOD,
        tags=[category] if category else [],
        metadata=BookMetadata(
            category=category,
            upc=product_info.get(cfg.PRODUCT_INFO_UPC),
            price=_parse_amount(price),
            currency=cfg.CURRENCY_SYMBOLS.get(price[0]) if price else None,
            availability=availability,
            in_stock=_is_in_stock(availability),
            stock_count=_parse_int(availability),
            rating=_parse_rating(product.select_one(cfg.RATING_SELECTOR)),
            review_count=_parse_int(product_info.get(cfg.PRODUCT_INFO_REVIEW_COUNT)),
            image_url=try_normalize_url(image_src, base_url=page_url) if image_src else None,
        ),
    )


def _product_information(product: Tag) -> dict[str, str]:
    return {
        collapse_whitespace(row.th.get_text()): collapse_whitespace(row.td.get_text())
        for row in product.select(cfg.PRODUCT_INFO_ROW_SELECTOR)
        if row.th and row.td
    }


def _book_description(product: Tag) -> str:
    heading = product.select_one(cfg.DESCRIPTION_HEADING_SELECTOR)
    paragraph = heading.find_next_sibling("p") if heading else None
    if paragraph is None:
        return ""
    description = collapse_whitespace(paragraph.get_text())
    without_more_link = re.sub(cfg.DESCRIPTION_MORE_LINK_PATTERN, "", description)
    return remove_repeated_teaser(without_more_link)


def _category(soup: BeautifulSoup) -> str | None:
    crumbs = [collapse_whitespace(a.get_text()) for a in soup.select(cfg.BREADCRUMB_LINK_SELECTOR)]
    if len(crumbs) < cfg.MIN_BREADCRUMBS_WITH_CATEGORY:
        return None
    # Home > Books > Category: the last crumb, unless it's a placeholder with no topic.
    category = crumbs[-1]
    return None if category in cfg.PLACEHOLDER_CATEGORIES else category


def _is_in_stock(availability: str | None) -> bool | None:
    if availability is None:
        return None
    return availability.lower().startswith(cfg.IN_STOCK_PREFIX)


def _parse_amount(text: str | None) -> float | None:
    match = re.search(r"\d[\d,]*(?:\.\d+)?", text or "")
    return float(match.group().replace(",", "")) if match else None


def _parse_int(text: str | None) -> int | None:
    match = re.search(r"\d+", text or "")
    return int(match.group()) if match else None


def _parse_rating(tag: Tag | None) -> int | None:
    classes = tag.get_attribute_list("class") if tag else []
    return next(
        (cfg.RATING_CLASS_WORDS[name] for name in classes if name in cfg.RATING_CLASS_WORDS), None
    )
