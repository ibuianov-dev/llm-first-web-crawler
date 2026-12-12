"""Builds the output Document from a parsed page: ids, hashes and length signals."""

import hashlib
from datetime import datetime
from urllib.parse import urlsplit

from ..config.enrichment import AVERAGE_READING_WORDS_PER_MINUTE, READING_TIME_DECIMALS
from ..models.document import Document
from ..models.page import ParsedPage


def build_document(page: ParsedPage, fetched_at: datetime, crawl_depth: int = 0) -> Document:
    body = page.content.body_text
    word_count = len(body.split())
    # id hashes the URL and content_hash only the text (never fetched_at), so an unchanged
    # page gets the same values on every run.
    return Document(
        id=_sha256_hex(page.canonical_url),
        url=page.canonical_url,
        title=page.content.title,
        body_text=body,
        content_type=page.content.content_type,
        language=page.language,
        word_count=word_count,
        char_count=len(body),
        reading_time_minutes=_reading_time_minutes(word_count),
        content_hash=_sha256_hex(body),
        fetched_at=fetched_at,
        source_domain=urlsplit(page.canonical_url).hostname or "",
        crawl_depth=crawl_depth,
        extraction_method=page.content.extraction_method,
        tags=page.content.tags,
        metadata=page.content.metadata,
    )


def _reading_time_minutes(word_count: int) -> float:
    return round(word_count / AVERAGE_READING_WORDS_PER_MINUTE, READING_TIME_DECIMALS)


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
