import json
from pathlib import Path

import httpx
import pytest

from src import cli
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
