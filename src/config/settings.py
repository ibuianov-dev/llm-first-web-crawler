import re

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    timeout_seconds: float = Field(default=10.0, gt=0)
    user_agent: str = Field(default="llm-first-web-crawler/0.1", min_length=1)
    max_pages: int | None = Field(default=100, ge=1)
    max_fetches: int | None = Field(default=1000, ge=1)
    max_depth: int | None = Field(default=None, ge=0)
    max_page_bytes: int = Field(default=5 * 1024 * 1024, ge=1)
    request_delay_seconds: float = Field(default=0.5, ge=0)
    concurrency: int = Field(default=2, ge=1, le=8)
    max_attempts: int = Field(default=3, ge=1, le=10)
    backoff_base_seconds: float = Field(default=1.0, ge=0)
    include_patterns: tuple[str, ...] = ()
    exclude_patterns: tuple[str, ...] = ()

    @field_validator("user_agent")
    @classmethod
    def _must_be_a_valid_header_value(cls, user_agent: str) -> str:
        if not (user_agent.isascii() and user_agent.isprintable()):
            raise ValueError("must be printable ASCII without line breaks")
        return user_agent

    @field_validator("include_patterns", "exclude_patterns")
    @classmethod
    def _must_be_valid_regexes(cls, patterns: tuple[str, ...]) -> tuple[str, ...]:
        for pattern in patterns:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"invalid regex {pattern!r}: {exc}") from exc
        return patterns
