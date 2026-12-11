from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from src.models.document import Document
from src.models.fetch import FetchResult
from src.models.page import Extraction, ParsedPage
from src.parsing.parser import parse_page
from src.transforming.transformer import build_document

FETCHED_AT = datetime(2026, 1, 1, tzinfo=UTC)


def make_page(url: str, body: str) -> ParsedPage:
    return ParsedPage(
        canonical_url=url,
        language="en",
        content=Extraction(
            title="Title",
            body_text=body,
            content_type="article",
            extraction_method="main_element",
            tags=[],
            metadata=None,
        ),
        links=[],
    )


def test_book_document_has_counts_and_signals(book_page: FetchResult) -> None:
    document = build_document(parse_page(book_page), FETCHED_AT)

    assert document.word_count == 103
    assert document.char_count == len(document.body_text)
    assert document.reading_time_minutes == 0.5
    assert document.source_domain == "books.toscrape.com"
    assert document.crawl_depth == 0
    assert document.schema_version == "0.2.0"


def test_same_url_gives_same_id_and_same_text_gives_same_hash() -> None:
    first = build_document(make_page("https://example.com/a", "same text"), FETCHED_AT)
    rerun = build_document(make_page("https://example.com/a", "same text"), datetime.now(UTC))
    other_url = build_document(make_page("https://example.com/b", "same text"), FETCHED_AT)

    assert first.id == rerun.id
    assert first.content_hash == rerun.content_hash
    assert first.id != other_url.id
    assert first.content_hash == other_url.content_hash


def test_empty_body_is_a_valid_document() -> None:
    document = build_document(make_page("https://example.com/a", ""), FETCHED_AT)

    assert document.word_count == 0
    assert document.reading_time_minutes == 0


def test_document_rejects_unknown_fields_and_bad_values(book_page: FetchResult) -> None:
    valid = build_document(parse_page(book_page), FETCHED_AT).model_dump()

    with pytest.raises(ValidationError):
        Document.model_validate({**valid, "unexpected": 1})
    with pytest.raises(ValidationError):
        Document.model_validate({**valid, "word_count": -1})
    with pytest.raises(ValidationError):
        Document.model_validate({**valid, "content_type": "blog"})


def test_document_round_trips_through_json(book_page: FetchResult) -> None:
    document = build_document(parse_page(book_page), FETCHED_AT)
    assert Document.model_validate_json(document.model_dump_json()) == document
