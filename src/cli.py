import argparse
import asyncio
import logging
import sys
from urllib.parse import urlsplit

from .config.cli import JSON_INDENT, LOG_FORMAT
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

    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    try:
        document = asyncio.run(scrape_page(args.url, Settings(timeout_seconds=args.timeout)))
    except FetchError as exc:
        logger.error("could not scrape page: %s", exc)
        return 1

    if document.content_type == "listing":
        logger.info("listing page: the crawler will follow its links but not save it")
    if not document.body_text:
        logger.warning("no main text found on %s", document.url)
    print(document.model_dump_json(indent=JSON_INDENT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
