"""Command-line entry points: scrape-site, scrape-page, analyze-output and export-schema."""

import argparse
import asyncio
import json
import logging
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn
from urllib.parse import urlsplit

from pydantic import BaseModel, ValidationError

from .analytics.report import build_report, render_report
from .config.cli import (
    DEFAULT_OUTPUT_PATH,
    DURATION_DECIMALS,
    EXIT_INTERRUPTED,
    JSON_INDENT,
    LOG_DATE_FORMAT,
    LOG_FORMAT,
    QUIET_LOGGERS,
    SCHEMA_OUTPUT_PATH,
)
from .config.settings import Settings
from .config.urls import ALLOWED_SCHEMES
from .crawling.crawler import Crawler
from .fetching.fetcher import RateLimiter, create_client, fetch_with_retries
from .models.crawl import CrawlResult, FailureRecord, RunSummary
from .models.document import SCHEMA_VERSION, Document
from .models.fetch import FetchError
from .parsing.parser import parse_page
from .storage.jsonl import (
    default_failure_log_path,
    ensure_writable,
    read_jsonl,
    write_jsonl_atomically,
)
from .transforming.transformer import build_document
from .urls import try_normalize_url

logger = logging.getLogger(__name__)

_SETTING_OPTIONS = {
    "max_pages": ("--max-pages", int, "documents to save before stopping"),
    "max_fetches": ("--max-fetches", int, "URLs to fetch, saved or not, before stopping"),
    "max_depth": ("--max-depth", int, "stop following links beyond this BFS distance"),
    "max_page_bytes": ("--max-page-bytes", int, "skip pages larger than this, after decompression"),
    "request_delay_seconds": ("--delay", float, "seconds between any two requests"),
    "concurrency": ("--concurrency", int, "requests in flight at once"),
    "max_attempts": ("--max-attempts", int, "tries per URL on timeouts, 429 and 5xx"),
    "backoff_base_seconds": ("--backoff", float, "first retry wait, doubled on each retry"),
    "timeout_seconds": (
        "--timeout",
        float,
        "seconds allowed per request, redirects and body included",
    ),
    "user_agent": ("--user-agent", str, "User-Agent header"),
}


def scrape_site_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Crawl one website and write its pages as JSONL documents."
    )
    parser.add_argument("--start-url", required=True, help="seed URL; only its host is crawled")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(DEFAULT_OUTPUT_PATH),
        help="JSONL file to write, replaced on each run (default: %(default)s)",
    )
    parser.add_argument(
        "--failures",
        type=Path,
        help="JSONL failure log (default: next to --output, e.g. output.failures.jsonl)",
    )
    parser.add_argument(
        "--include",
        dest="include_patterns",
        action="append",
        default=argparse.SUPPRESS,
        metavar="REGEX",
        help="only follow URLs matching this regex; repeatable (the start URL is always fetched)",
    )
    parser.add_argument(
        "--exclude",
        dest="exclude_patterns",
        action="append",
        default=argparse.SUPPRESS,
        metavar="REGEX",
        help="never follow URLs matching this regex; repeatable",
    )
    parser.add_argument(
        "--no-limit",
        action="store_true",
        help="remove the page and fetch limits and crawl every reachable page on the host",
    )
    _add_setting_options(parser, *_SETTING_OPTIONS)
    args = parser.parse_args(argv)
    _require_http_url(parser, args.start_url)
    settings = _settings_from_args(
        parser,
        args,
        *_SETTING_OPTIONS,
        "include_patterns",
        "exclude_patterns",
        **_explicit_limits(parser, args),
    )

    failure_log_path = args.failures or default_failure_log_path(args.output)
    _require_writable_outputs(parser, args.output, failure_log_path)

    _configure_logging()
    summary = asyncio.run(_scrape_site(args.start_url, settings, args.output, failure_log_path))
    print(summary.model_dump_json(indent=JSON_INDENT))
    if summary.stats.stop_reason == "interrupted":
        return EXIT_INTERRUPTED
    return 0 if summary.output_replaced else 1


async def _scrape_site(
    start_url: str, settings: Settings, output_path: Path, failure_log_path: Path
) -> RunSummary:
    started_at = datetime.now(UTC)
    started = time.monotonic()
    async with create_client(settings) as client:
        result = await _crawl_until_done_or_interrupted(Crawler(start_url, settings, client))

    # Rewritten even when empty, so the log never shows an earlier run's failures.
    failures_written = write_jsonl_atomically(failure_log_path, result.failures)
    # Zero documents usually means a wrong URL or a blocked crawler: keep the previous output.
    if result.documents:
        documents_written = write_jsonl_atomically(output_path, result.documents)
        logger.info("wrote %d documents to %s", documents_written, output_path)
    else:
        documents_written = 0
        logger.error("no documents saved; leaving %s unchanged", output_path)
    if failures_written:
        logger.warning("%d pages failed, see %s", failures_written, failure_log_path)

    return RunSummary(
        started_at=started_at,
        duration_seconds=round(time.monotonic() - started, DURATION_DECIMALS),
        output_path=str(output_path),
        output_replaced=bool(documents_written),
        documents_written=documents_written,
        failure_log_path=str(failure_log_path),
        failures_written=failures_written,
        stats=result.stats,
    )


async def _crawl_until_done_or_interrupted(crawler: Crawler) -> CrawlResult:
    try:
        return await crawler.run()
    except asyncio.CancelledError:
        # Ctrl-C cancels the crawl; uncancel so what was saved so far can still be written.
        if current_task := asyncio.current_task():
            current_task.uncancel()
        logger.warning("interrupted; writing what was saved so far")
        return crawler.result(interrupted=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scrape one page and print it as a JSON document.")
    parser.add_argument("url", help="absolute http(s) URL of the page to scrape")
    page_options = ("timeout_seconds", "user_agent", "max_page_bytes")
    _add_setting_options(parser, *page_options)
    args = parser.parse_args(argv)
    _require_http_url(parser, args.url)
    settings = _settings_from_args(parser, args, *page_options)

    _configure_logging()
    try:
        document = asyncio.run(scrape_page(args.url, settings))
    except FetchError as exc:
        logger.error("could not scrape page: %s", exc)
        return 1

    if document.content_type == "listing":
        logger.info("listing page: the crawler will follow its links but not save it")
    if not document.body_text:
        logger.warning("no main text found on %s", document.url)
    print(document.model_dump_json(indent=JSON_INDENT))
    return 0


async def scrape_page(url: str, settings: Settings) -> Document:
    async with create_client(settings) as client:
        fetched = await fetch_with_retries(client, url, settings, RateLimiter(0))
    return build_document(parse_page(fetched), fetched.fetched_at)


def analyze_output_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print statistics about a scrape-site output.")
    parser.add_argument("output", type=Path, help="JSONL file written by scrape-site")
    parser.add_argument(
        "--failures",
        type=Path,
        help="failure log (default: the one next to OUTPUT, if it exists)",
    )
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)
    if not args.output.is_file():
        parser.error(f"no such file: {args.output}")

    failure_log_path = args.failures or default_failure_log_path(args.output)
    documents = _read_or_fail(parser, args.output, Document)
    failures = (
        _read_or_fail(parser, failure_log_path, FailureRecord)
        if failure_log_path.is_file()
        else None
    )
    other_versions = {document.schema_version for document in documents} - {SCHEMA_VERSION}
    if other_versions:
        parser.error(
            f"{args.output} uses schema {', '.join(sorted(other_versions))}; "
            f"this version reads {SCHEMA_VERSION}"
        )

    report = build_report(documents, failures)
    print(report.model_dump_json(indent=JSON_INDENT) if args.json else render_report(report))
    return 0


def export_schema() -> int:
    output_path = Path(SCHEMA_OUTPUT_PATH)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    schema = Document.model_json_schema()
    output_path.write_text(json.dumps(schema, indent=JSON_INDENT) + "\n", encoding="utf-8")
    print(output_path)
    return 0


def _explicit_limits(
    parser: argparse.ArgumentParser, args: argparse.Namespace
) -> dict[str, int | None]:
    if not args.no_limit:
        return {}
    if hasattr(args, "max_pages") or hasattr(args, "max_fetches"):
        parser.error("--no-limit cannot be combined with --max-pages or --max-fetches")
    return {"max_pages": None, "max_fetches": None}


def _add_setting_options(parser: argparse.ArgumentParser, *setting_names: str) -> None:
    defaults = Settings()
    for name in setting_names:
        flag, value_type, help_text = _SETTING_OPTIONS[name]
        default = getattr(defaults, name)
        parser.add_argument(
            flag,
            dest=name,
            type=value_type,
            default=argparse.SUPPRESS,
            help=f"{help_text} (default: {'none' if default is None else default})",
        )


def _settings_from_args(
    parser: argparse.ArgumentParser,
    args: argparse.Namespace,
    *setting_names: str,
    **overrides: Any,
) -> Settings:
    given = {name: getattr(args, name) for name in setting_names if hasattr(args, name)}
    try:
        return Settings(**given, **overrides)
    except ValidationError as exc:
        _fail_with_first_validation_message(parser, exc)


def _read_or_fail[Model: BaseModel](
    parser: argparse.ArgumentParser, path: Path, model: type[Model]
) -> list[Model]:
    try:
        return read_jsonl(path, model)
    except ValueError as exc:
        parser.error(f"{path} is not a valid scrape-site file: {exc}")


def _require_http_url(parser: argparse.ArgumentParser, url: str) -> None:
    normalized = try_normalize_url(url)
    parts = urlsplit(normalized) if normalized else None
    if parts is None or parts.scheme not in ALLOWED_SCHEMES or not parts.hostname:
        parser.error(
            f"expected an absolute URL with a host and one of the schemes "
            f"{', '.join(ALLOWED_SCHEMES)}, got {url!r}"
        )


def _require_writable_outputs(
    parser: argparse.ArgumentParser, output_path: Path, failure_log_path: Path
) -> None:
    if output_path.resolve() == failure_log_path.resolve():
        parser.error("--failures must be a different file from --output")
    for path in (output_path, failure_log_path):
        try:
            ensure_writable(path)
        except OSError as exc:
            parser.error(f"cannot write {path}: {exc.strerror or exc}")


def _fail_with_first_validation_message(
    parser: argparse.ArgumentParser, error: ValidationError
) -> NoReturn:
    first = error.errors()[0]
    field = ".".join(str(part) for part in first["loc"])
    parser.error(f"{field}: {first['msg']}")


def _configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


if __name__ == "__main__":
    sys.exit(main())
