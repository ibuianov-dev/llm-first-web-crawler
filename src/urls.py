"""URL normalization, so each page has one URL, and the filters that decide what is followed."""

import re
from collections.abc import Sequence
from operator import itemgetter
from pathlib import PurePosixPath
from urllib.parse import SplitResult, parse_qsl, quote, quote_plus, unquote_plus, urljoin, urlsplit

from .config.urls import (
    ALLOWED_SCHEMES,
    DEFAULT_PORTS,
    HOST_ENCODING,
    INDEX_FILENAMES,
    NON_CONTENT_PATH_SEGMENTS,
    NON_HTML_EXTENSIONS,
    PATH_SAFE_CHARACTERS,
    PERCENT_ESCAPE_PATTERN,
    SEARCH_QUERY_PARAMS,
    SESSION_PARAMS,
    SESSION_PATH_PARAMETER_PATTERN,
    TRACKING_PARAM_PREFIXES,
    TRACKING_PARAMS,
    UNRESERVED_CHARACTERS,
)

_PERCENT_ESCAPE = re.compile(PERCENT_ESCAPE_PATTERN)
_SESSION_PATH_PARAMETER = re.compile(SESSION_PATH_PARAMETER_PATTERN, re.IGNORECASE)


def normalize_url(url: str, base_url: str | None = None) -> str:
    absolute_url = urljoin(base_url, url) if base_url else url
    parts = urlsplit(absolute_url.strip())
    scheme = parts.scheme.lower()
    return SplitResult(
        scheme=scheme,
        netloc=_netloc_without_default_port(parts, scheme),
        path=_normalize_path(parts.path or "/"),
        query=_normalize_query(parts.query),
        fragment="",
    ).geturl()


def try_normalize_url(url: str, base_url: str | None = None) -> str | None:
    try:
        return normalize_url(url, base_url)
    except ValueError:
        return None


def is_crawlable(url: str, allowed_host: str) -> bool:
    parts = urlsplit(url)
    return (
        parts.scheme in ALLOWED_SCHEMES
        and parts.hostname == allowed_host
        and not _points_to_non_html_file(parts.path)
        and not _is_non_content_page(parts)
    )


def passes_url_filters(
    url: str, include: Sequence[re.Pattern[str]], exclude: Sequence[re.Pattern[str]]
) -> bool:
    is_included = not include or any(pattern.search(url) for pattern in include)
    is_excluded = any(pattern.search(url) for pattern in exclude)
    return is_included and not is_excluded


def _points_to_non_html_file(path: str) -> bool:
    return PurePosixPath(path).suffix.lower() in NON_HTML_EXTENSIONS


def _is_non_content_page(parts: SplitResult) -> bool:
    # Whole segments only, so a book slug that contains "search" is still followed.
    segment_names = {PurePosixPath(segment).stem.lower() for segment in parts.path.split("/")}
    query_keys = {key.lower() for key, _ in parse_qsl(parts.query, keep_blank_values=True)}
    return bool(segment_names & NON_CONTENT_PATH_SEGMENTS or query_keys & SEARCH_QUERY_PARAMS)


def _netloc_without_default_port(parts: SplitResult, scheme: str) -> str:
    host = _ascii_host(parts.hostname or "")
    if parts.port in (None, DEFAULT_PORTS.get(scheme)):
        return host
    return f"{host}:{parts.port}"


def _ascii_host(hostname: str) -> str:
    host = hostname.rstrip(".")
    if ":" in host:
        return f"[{host}]"
    return host if host.isascii() else host.encode(HOST_ENCODING).decode("ascii")


def _normalize_path(path: str) -> str:
    without_session = _SESSION_PATH_PARAMETER.sub("", path)
    encoded = quote(
        _PERCENT_ESCAPE.sub(_decode_if_unreserved, without_session), PATH_SAFE_CHARACTERS
    )
    return _strip_index_filename(_remove_dot_segments(encoded))


# %7Euser and ~user are the same URL: decode unreserved characters, upper-case other escapes.
def _decode_if_unreserved(escape: re.Match[str]) -> str:
    character = chr(int(escape.group()[1:], 16))
    return character if character in UNRESERVED_CHARACTERS else escape.group().upper()


# urljoin only resolves . and .. while joining, so URLs given without a base need this too.
# Never climbs above the root.
def _remove_dot_segments(path: str) -> str:
    segments: list[str] = []
    for segment in path.split("/"):
        if segment == "..":
            if len(segments) > 1:
                segments.pop()
        elif segment != ".":
            segments.append(segment)
    resolved = "/".join(segments)
    if path.endswith(("/.", "/..")):
        resolved += "/"
    return resolved or "/"


def _strip_index_filename(path: str) -> str:
    for filename in INDEX_FILENAMES:
        if path.endswith("/" + filename):
            return path.removesuffix(filename)
    return path


def _normalize_query(query: str) -> str:
    fields = [field.partition("=") for field in query.split("&") if field]
    decoded = [
        (unquote_plus(key), separator, unquote_plus(value)) for key, separator, value in fields
    ]
    # Sorted by key only (a stable sort), so repeated keys keep their order.
    kept = sorted(
        (field for field in decoded if not _is_ignored_param(field[0])), key=itemgetter(0)
    )
    return "&".join(
        f"{quote_plus(key)}{separator}{quote_plus(value)}" for key, separator, value in kept
    )


def _is_ignored_param(key: str) -> bool:
    key = key.lower()
    return (
        key in TRACKING_PARAMS or key in SESSION_PARAMS or key.startswith(TRACKING_PARAM_PREFIXES)
    )
