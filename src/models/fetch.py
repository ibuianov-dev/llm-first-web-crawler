from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FetchResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    requested_url: str
    url_after_redirects: str
    status_code: int
    content: bytes
    declared_charset: str | None
    fetched_at: datetime


class FetchError(Exception):
    def __init__(self, url: str, reason: str, status_code: int | None = None) -> None:
        super().__init__(f"{reason}: {url}")
        self.url = url
        self.reason = reason
        self.status_code = status_code
