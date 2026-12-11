from pydantic import BaseModel, ConfigDict

from .document import ContentType
from .metadata import SiteMetadata


class Extraction(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    title: str | None
    body_text: str
    content_type: ContentType
    extraction_method: str
    tags: list[str]
    metadata: SiteMetadata | None


class ParsedPage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    canonical_url: str
    language: str | None
    content: Extraction
    links: list[str]
