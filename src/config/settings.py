from pydantic import BaseModel, ConfigDict, Field


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    timeout_seconds: float = Field(default=10.0, gt=0)
    user_agent: str = Field(default="llm-first-web-crawler/0.1", min_length=1)
    max_pages: int | None = Field(default=100, ge=1)
    max_fetches: int | None = Field(default=1000, ge=1)
    max_depth: int | None = Field(default=None, ge=0)
    request_delay_seconds: float = Field(default=0.5, ge=0)
    concurrency: int = Field(default=2, ge=1, le=8)
    max_attempts: int = Field(default=3, ge=1, le=10)
    backoff_base_seconds: float = Field(default=1.0, ge=0)
