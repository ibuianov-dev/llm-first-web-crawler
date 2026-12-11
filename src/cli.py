import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import ValidationError

from .config.cli import JSON_INDENT, LOG_FORMAT, QUIET_LOGGERS, SCHEMA_OUTPUT_PATH
from .config.settings import Settings
from .config.urls import ALLOWED_SCHEMES
from .fetching.fetcher import create_client, fetch_page
from .models.document import Document
from .models.fetch import FetchError
from .parsing.parser import parse_page
from .transforming.transformer import build_document

logger = logging.getLogger(__name__)


async def scrape_page(url: str, settings: Settings) -> Document:
    async with create_client(settings) as client:
        fetched = await fetch_page(client, url)
    return build_document(parse_page(fetched), fetched.fetched_at)


def main(argv: list[str] | None = None) -> int:
    defaults = Settings()
    parser = argparse.ArgumentParser(description="Scrape one page and print it as a JSON document.")
    parser.add_argument("url", help="absolute http(s) URL of the page to scrape")
    parser.add_argument(
        "--timeout",
        type=float,
        default=defaults.timeout_seconds,
        help="request timeout in seconds (default: %(default)s)",
    )
    args = parser.parse_args(argv)
    if urlsplit(args.url).scheme not in ALLOWED_SCHEMES:
        parser.error(f"url scheme must be one of: {', '.join(ALLOWED_SCHEMES)}")
    try:
        settings = Settings(timeout_seconds=args.timeout)
    except ValidationError as exc:
        parser.error(_first_validation_message(exc))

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


def _configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


def _first_validation_message(error: ValidationError) -> str:
    first = error.errors()[0]
    field = ".".join(str(part) for part in first["loc"])
    return f"{field}: {first['msg']}"


def export_schema() -> int:
    output_path = Path(SCHEMA_OUTPUT_PATH)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    schema = Document.model_json_schema()
    output_path.write_text(json.dumps(schema, indent=JSON_INDENT) + "\n", encoding="utf-8")
    print(output_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
