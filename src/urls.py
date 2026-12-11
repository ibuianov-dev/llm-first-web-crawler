from urllib.parse import SplitResult, parse_qsl, urlencode, urljoin, urlsplit

from .config.urls import DEFAULT_PORTS, INDEX_FILENAMES, TRACKING_PARAM_PREFIXES, TRACKING_PARAMS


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
