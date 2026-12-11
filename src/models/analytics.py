from pydantic import BaseModel, ConfigDict


class LengthStats(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    mean: float
    median: float
    p90: float
    min: int
    max: int


class OutputReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    documents: int
    duplicate_ids: int
    duplicate_content: int
    empty_bodies: int
    with_metadata: int
    word_count: LengthStats
    char_count: LengthStats
    total_reading_time_minutes: float
    content_types: dict[str, int]
    languages: dict[str, int]
    extraction_methods: dict[str, int]
    crawl_depths: dict[int, int]
    top_tags: dict[str, int]
    failures: int | None
    failure_types: dict[str, int]
