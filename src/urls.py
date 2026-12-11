from pathlib import PurePosixPath
from urllib.parse import SplitResult, parse_qsl, urlencode, urljoin, urlsplit

from .config.urls import (
    ALLOWED_SCHEMES,
    DEFAULT_PORTS,
    INDEX_FILENAMES,
    NON_CONTENT_PATH_SEGMENTS,
    NON_HTML_EXTENSIONS,
    SEARCH_QUERY_PARAMS,
    TRACKING_PARAM_PREFIXES,
    TRACKING_PARAMS,
)


def normalize_url(url: str, base_url: str | None = None) -> str:
    absolute_url = urljoin(base_url, url) if base_url else url
    parts = urlsplit(absolute_url.strip())
    scheme = parts.scheme.lower()
    return SplitResult(
        scheme=scheme,
        netloc=_netloc_without_default_port(parts, scheme),
        path=_strip_index_filename(_remove_dot_segments(parts.path or "/")),
        query=_sorted_query_without_tracking(parts.query),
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


def _points_to_non_html_file(path: str) -> bool:
    return PurePosixPath(path).suffix.lower() in NON_HTML_EXTENSIONS


def _is_non_content_page(parts: SplitResult) -> bool:
    segment_names = {PurePosixPath(segment).stem.lower() for segment in parts.path.split("/")}
    query_keys = {key.lower() for key, _ in parse_qsl(parts.query, keep_blank_values=True)}
    return bool(segment_names & NON_CONTENT_PATH_SEGMENTS or query_keys & SEARCH_QUERY_PARAMS)


def _netloc_without_default_port(parts: SplitResult, scheme: str) -> str:
    host = (parts.hostname or "").lower()
    if parts.port in (None, DEFAULT_PORTS.get(scheme)):
        return host
    return f"{host}:{parts.port}"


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


def _sorted_query_without_tracking(query: str) -> str:
    params = parse_qsl(query, keep_blank_values=True)
    return urlencode(sorted((key, value) for key, value in params if not _is_tracking_param(key)))


def _is_tracking_param(key: str) -> bool:
    key = key.lower()
    return key in TRACKING_PARAMS or key.startswith(TRACKING_PARAM_PREFIXES)
