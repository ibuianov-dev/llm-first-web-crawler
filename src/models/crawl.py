from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .document import Document
from .fetch import FetchErrorType

FailureType = FetchErrorType | Literal["processing_error"]
PageOutcome = Literal[
    "saved",
    "not_content",
    "canonical_elsewhere",
    "duplicate_url",
    "duplicate_content",
    "over_limit",
    "failed",
]
StopReason = Literal["max_pages", "max_fetches", "frontier_exhausted", "interrupted"]


class QueuedUrl(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    url: str
    depth: int = Field(ge=0)


class FailureRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    url: str = Field(description="Normalized URL that could not be processed.")
    error_type: FailureType = Field(description="Category of the failure.")
    message: str = Field(description="Human-readable reason.")
    status_code: int | None = Field(description="HTTP status, if a response was received.")
    attempts: int | None = Field(
        ge=1, description="Requests made before giving up; null for processing errors."
    )
    crawl_depth: int = Field(ge=0, description="BFS distance from the seed URL.")
    failed_at: datetime = Field(description="When the failure was recorded, in UTC.")


class CrawlStats(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    seed_url: str
    stop_reason: StopReason
    urls_discovered: int = Field(ge=0)
    urls_not_visited: int = Field(ge=0)
    pages_fetched: int = Field(ge=0)
    outcomes: dict[PageOutcome, int]


class CrawlResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    documents: list[Document]
    failures: list[FailureRecord]
    stats: CrawlStats


class RunSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    started_at: datetime
    duration_seconds: float = Field(ge=0)
    output_path: str
    output_replaced: bool
    documents_written: int = Field(ge=0)
    failure_log_path: str
    failures_written: int = Field(ge=0)
    stats: CrawlStats
