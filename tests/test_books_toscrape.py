from src.models.fetch import FetchResult
from src.models.metadata import BookMetadata
from src.parsing.parser import parse_page
from tests.conftest import BOOK_WITH_UNEVEN_TEASER_URL, make_fetch_result


def test_book_page_extracts_title_description_and_metadata(book_page: FetchResult) -> None:
    page = parse_page(book_page)

    assert page.canonical_url == "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/"
    assert page.language == "en"
    assert page.content.title == "A Light in the Attic"
    assert page.content.content_type == "product_page"
    assert page.content.extraction_method == "site:books.toscrape.com"
    assert page.content.tags == ["Poetry"]
    assert page.content.metadata == BookMetadata(
        category="Poetry",
        upc="a897fe39b1053632",
        price=51.77,
        currency="GBP",
        availability="In stock (22 available)",
        in_stock=True,
        stock_count=22,
        rating=3,
        review_count=0,
        image_url="https://books.toscrape.com/media/cache/fe/72/fe72f0532301ec28892ae79a629a293c.jpg",
    )


def test_book_description_has_no_teaser_or_more_link(book_page: FetchResult) -> None:
    body = parse_page(book_page).content.body_text

    assert body.startswith("It's hard to imagine a world without A Light in the Attic.")
    assert body.count("It's hard to imagine") == 1
    assert not body.endswith("...more")
    assert "£" not in body


def test_book_without_description_keeps_metadata(
    book_without_description_page: FetchResult,
) -> None:
    page = parse_page(book_without_description_page)

    assert page.content.content_type == "product_page"
    assert page.content.body_text == ""
    assert page.content.title == "Alice in Wonderland (Alice's Adventures in Wonderland #1)"
    assert page.content.tags == ["Classics"]
    assert page.content.metadata is not None
    assert page.content.metadata.price is not None


def test_category_with_a_single_book_is_a_listing(category_page: FetchResult) -> None:
    page = parse_page(category_page)

    assert page.content.content_type == "listing"
    assert page.content.title == "Crime"
    assert page.content.metadata is None


def test_redesigned_book_page_falls_back_to_generic_extraction(book_page: FetchResult) -> None:
    redesigned_html = book_page.content.replace(b"product_page", b"renamed_page")
    redesigned = book_page.model_copy(update={"content": redesigned_html})

    page = parse_page(redesigned)

    assert page.content.extraction_method == "single_article"
    assert page.content.content_type == "article"
    assert page.content.title == "A Light in the Attic"
    assert "It's hard to imagine a world without A Light in the Attic" in page.content.body_text
    assert page.content.metadata is None


def test_teaser_is_removed_when_its_whitespace_differs_from_the_full_text() -> None:
    page = parse_page(
        make_fetch_result("book_teaser_whitespace_differs.html", BOOK_WITH_UNEVEN_TEASER_URL)
    )
    body = page.content.body_text

    opening = "From the authors of the New York Times bestseller George Washington"
    assert body.startswith(opening)
    assert body.count(opening) == 1


def test_placeholder_category_is_not_used_as_a_tag(book_page: FetchResult) -> None:
    placeholder_html = book_page.content.replace(b">Poetry</a>", b">Default</a>")
    page = parse_page(book_page.model_copy(update={"content": placeholder_html}))

    assert page.content.tags == []
    assert page.content.metadata is not None
    assert page.content.metadata.category is None
