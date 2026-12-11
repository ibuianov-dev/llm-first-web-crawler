from typing import Any

from pydantic import BaseModel, ConfigDict

from .document import ContentType


class Extraction(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    title: str | None
    body_text: str
    content_type: ContentType
    extraction_method: str
    metadata: dict[str, Any]


class ParsedPage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    canonical_url: str
    language: str | None
    content: Extraction
