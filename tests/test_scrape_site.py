import asyncio
import json
from pathlib import Path

import httpx
import pytest

from src import cli
from src.config.settings import Settings
from src.fetching.fetcher import create_client
from src.models.crawl import FailureRecord
from src.models.document import Document
from src.storage.jsonl import read_jsonl

PAGES = {
    "/": '<html><body><article><a href="/a">a</a></article><article><a href="/b">b</a>'
    '</article><a href="/missing">missing</a></body></html>',
    "/a": '<html lang="en"><body><main><p>Alpha page</p></main></body></html>',
    "/b": '<html lang="en"><body><main><p>Bravo page</p></main></body></html>',
}


def serve(request: httpx.Request) -> httpx.Response:
    page = PAGES.get(request.url.path)
    if page is None:
        return httpx.Response(404)
    return httpx.Response(200, headers={"content-type": "text/html"}, text=page)


@pytest.fixture(autouse=True)
def fake_site(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli, "create_client", lambda settings: create_client(settings, httpx.MockTransport(serve))
    )


def run(output: Path, *extra: str) -> int:
    return cli.scrape_site_main(
        ["--start-url", "https://example.com/", "--output", str(output), "--delay", "0", *extra]
    )


def test_writes_valid_documents_and_a_failure_log(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "out.jsonl"

    assert run(output) == 0

    documents = read_jsonl(output, Document)
    assert sorted(document.url for document in documents) == [
        "https://example.com/a",
        "https://example.com/b",
    ]
    [failure] = read_jsonl(tmp_path / "out.failures.jsonl", FailureRecord)
    assert failure.status_code == 404
    summary = json.loads(capsys.readouterr().out)
    assert summary["documents_written"] == 2
    assert summary["failures_written"] == 1


def test_running_twice_gives_the_same_records_without_duplicates(tmp_path: Path) -> None:
    output = tmp_path / "out.jsonl"
    run(output)
    first_ids = sorted(document.id for document in read_jsonl(output, Document))
    run(output)
    second_ids = sorted(document.id for document in read_jsonl(output, Document))

    assert first_ids == second_ids
    assert len(second_ids) == len(set(second_ids))


def test_run_without_documents_leaves_previous_output_untouched(tmp_path: Path) -> None:
    output = tmp_path / "out.jsonl"
    run(output)
    before = output.read_bytes()

    exit_code = cli.scrape_site_main(
        ["--start-url", "https://example.com/missing", "--output", str(output), "--delay", "0"]
    )

    assert exit_code == 1
    assert output.read_bytes() == before
    assert len(read_jsonl(tmp_path / "out.failures.jsonl", FailureRecord)) == 1


def test_custom_failure_log_path(tmp_path: Path) -> None:
    failures = tmp_path / "logs" / "failed.jsonl"
    run(tmp_path / "out.jsonl", "--failures", str(failures))

    assert failures.exists()


@pytest.mark.parametrize(
    ("option", "value", "field"),
    [
        ("--max-pages", "0", "max_pages"),
        ("--concurrency", "50", "concurrency"),
        ("--delay", "-1", "request_delay_seconds"),
    ],
)
def test_invalid_settings_are_argument_errors(
    option: str, value: str, field: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        run(tmp_path / "out.jsonl", option, value)

    assert exit_info.value.code == 2
    assert field in capsys.readouterr().err


def test_no_limit_removes_both_limits(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(tmp_path / "out.jsonl", "--no-limit") == 0
    assert json.loads(capsys.readouterr().out)["stats"]["stop_reason"] == "frontier_exhausted"


@pytest.mark.parametrize("limit", ["--max-pages", "--max-fetches"])
def test_no_limit_cannot_be_combined_with_a_limit(
    limit: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        run(tmp_path / "out.jsonl", "--no-limit", limit, "10")

    assert exit_info.value.code == 2
    assert "--no-limit" in capsys.readouterr().err


def test_max_fetches_stops_the_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(tmp_path / "out.jsonl", "--max-fetches", "2")
    assert json.loads(capsys.readouterr().out)["stats"]["stop_reason"] == "max_fetches"


def test_include_and_exclude_flags_are_repeatable(tmp_path: Path) -> None:
    output = tmp_path / "out.jsonl"
    run(output, "--include", "/a", "--include", "/b", "--exclude", "/b")

    assert [document.url for document in read_jsonl(output, Document)] == ["https://example.com/a"]


def test_invalid_regex_is_an_argument_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        run(tmp_path / "out.jsonl", "--include", "[unclosed")

    assert exit_info.value.code == 2
    assert "invalid regex" in capsys.readouterr().err


@pytest.mark.parametrize(
    "start_url", ["https://", "http://[::1", "http://example.com:99999/", "ftp://example.com/"]
)
def test_malformed_start_url_is_an_argument_error(
    start_url: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.scrape_site_main(["--start-url", start_url, "--output", str(tmp_path / "out.jsonl")])

    assert exit_info.value.code == 2
    assert "expected an absolute URL" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_unwritable_output_fails_before_crawling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    requests: list[str] = []
    monkeypatch.setattr(
        cli,
        "create_client",
        lambda settings: create_client(
            settings, httpx.MockTransport(lambda r: requests.append(str(r.url)) or serve(r))
        ),
    )

    with pytest.raises(SystemExit) as exit_info:
        run(tmp_path)

    assert exit_info.value.code == 2
    assert "is a directory" in capsys.readouterr().err
    assert requests == []


def test_failure_log_must_not_overwrite_the_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "out.jsonl"
    with pytest.raises(SystemExit) as exit_info:
        run(output, "--failures", str(output))

    assert exit_info.value.code == 2
    assert "--failures" in capsys.readouterr().err


def test_user_agent_with_a_line_break_is_an_argument_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        run(tmp_path / "out.jsonl", "--user-agent", "bot\r\nX-Injected: 1")

    assert exit_info.value.code == 2
    assert "user_agent" in capsys.readouterr().err


def test_interrupted_run_writes_what_was_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "out.jsonl"
    settings = Settings(request_delay_seconds=0, concurrency=1)

    async def run_and_interrupt() -> cli.RunSummary:
        hanging_request_started = asyncio.Event()

        async def serve_then_hang_on_b(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/b":
                hanging_request_started.set()
                await asyncio.Event().wait()
            return serve(request)

        monkeypatch.setattr(
            cli,
            "create_client",
            lambda settings: create_client(settings, httpx.MockTransport(serve_then_hang_on_b)),
        )
        scrape = asyncio.create_task(
            cli._scrape_site("https://example.com/", settings, output, tmp_path / "f.jsonl")
        )
        await hanging_request_started.wait()
        scrape.cancel()
        return await scrape

    summary = asyncio.run(run_and_interrupt())

    assert summary.stats.stop_reason == "interrupted"
    assert summary.output_replaced
    assert [document.url for document in read_jsonl(output, Document)] == ["https://example.com/a"]
