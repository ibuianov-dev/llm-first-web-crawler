from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .metadata import SiteMetadata

SCHEMA_VERSION = "0.2.0"

ContentType = Literal["product_page", "article", "listing", "page"]

SHA256_PATTERN = r"^[0-9a-f]{64}$"
ISO_639_1_PATTERN = r"^[a-z]{2}$"


class Document(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(
        pattern=SHA256_PATTERN, description="SHA-256 of the normalized URL. Stable across runs."
    )
    url: str = Field(description="Normalized canonical URL.")
    title: str | None = Field(description="Page or product title.")
    body_text: str = Field(description="Cleaned main content, one line per block.")
    content_type: ContentType = Field(description="Kind of page, for filtering.")
    language: str | None = Field(
        pattern=ISO_639_1_PATTERN, description="ISO 639-1 code the page declares."
    )
    word_count: int = Field(ge=0, description="Words in body_text.")
    char_count: int = Field(ge=0, description="Characters in body_text.")
    reading_time_minutes: float = Field(ge=0, description="Estimated from word_count.")
    content_hash: str = Field(
        pattern=SHA256_PATTERN,
        description="SHA-256 of body_text, for duplicate and change detection.",
    )
    fetched_at: datetime = Field(description="When the page was fetched, in UTC.")
    source_domain: str = Field(description="Host the page was crawled from.")
    crawl_depth: int = Field(ge=0, description="BFS distance from the seed URL.")
    extraction_method: str = Field(description="Which extraction strategy produced body_text.")
    tags: list[str] = Field(description="Topic labels for filtering, e.g. the book category.")
    metadata: SiteMetadata | None = Field(
        description="Structured fields from a site extractor; null for generic extraction."
    )
    schema_version: str = Field(
        default=SCHEMA_VERSION, description="Bumped when the schema changes."
    )
