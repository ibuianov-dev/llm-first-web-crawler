from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

FetchErrorType = Literal[
    "timeout",
    "network_error",
    "invalid_request",
    "http_error",
    "not_html",
    "too_large",
    "off_site_redirect",
    "too_many_redirects",
]


class FetchResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    requested_url: str
    url_after_redirects: str
    status_code: int
    content: bytes
    declared_charset: str | None
    fetched_at: datetime


class FetchError(Exception):
    def __init__(
        self,
        url: str,
        error_type: FetchErrorType,
        reason: str,
        status_code: int | None = None,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(f"{reason}: {url}")
        self.url: str = url
        self.error_type: FetchErrorType = error_type
        self.reason: str = reason
        self.status_code: int | None = status_code
        self.retry_after_seconds: float | None = retry_after_seconds
        self.attempts: int = 1
