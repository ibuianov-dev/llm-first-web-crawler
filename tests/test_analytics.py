import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.analytics.report import build_report, length_stats, render_report
from src.cli import analyze_output_main
from src.models.crawl import FailureRecord, FailureType
from src.models.document import Document
from src.models.fetch import FetchResult
from src.parsing.parser import parse_page
from src.storage.jsonl import write_jsonl_atomically
from src.transforming.transformer import build_document

NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def documents(
    book_page: FetchResult, book_without_description_page: FetchResult, generic_page: FetchResult
) -> list[Document]:
    pages = [book_page, book_without_description_page, generic_page]
    return [build_document(parse_page(page), NOW, depth) for depth, page in enumerate(pages)]


def failure(error_type: FailureType) -> FailureRecord:
    return FailureRecord(
        url="https://x.com/",
        error_type=error_type,
        message="m",
        status_code=None,
        attempts=1,
        crawl_depth=0,
        failed_at=NOW,
    )


def test_report_counts_the_collection(documents: list[Document]) -> None:
    report = build_report(documents, [failure("timeout"), failure("timeout")])

    assert report.documents == 3
    assert report.duplicate_ids == 0
    assert report.empty_bodies == 1
    assert report.with_metadata == 2
    assert report.content_types == {"product_page": 2, "page": 1}
    assert report.crawl_depths == {0: 1, 1: 1, 2: 1}
    assert report.word_count.max == max(document.word_count for document in documents)
    assert report.failures == 2
    assert report.failure_types == {"timeout": 2}


def test_duplicates_are_reported_but_empty_bodies_are_not_duplicates(
    documents: list[Document],
) -> None:
    empty_copy = documents[1].model_copy(update={"url": "https://other/", "id": "f" * 64})
    report = build_report([*documents, documents[0], empty_copy], None)

    assert report.duplicate_ids == 1
    assert report.duplicate_content == 1
    assert report.failures is None


def test_missing_language_is_reported_as_unknown(documents: list[Document]) -> None:
    unlabeled = documents[0].model_copy(update={"language": None})
    assert build_report([unlabeled], None).languages == {"unknown": 1}


@pytest.mark.parametrize(
    ("values", "expected_median", "expected_p90"),
    [([5], 5, 5), ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 5.5, 9.1)],
)
def test_length_stats(values: list[int], expected_median: float, expected_p90: float) -> None:
    stats = length_stats(values)
    assert stats.median == expected_median
    assert stats.p90 == expected_p90


def test_empty_collection_renders_without_errors() -> None:
    text = render_report(build_report([], None))
    assert "documents" in text
    assert "Failures" not in text


def test_cli_reads_output_and_failure_log(
    documents: list[Document], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "out.jsonl"
    write_jsonl_atomically(output, documents)
    write_jsonl_atomically(tmp_path / "out.failures.jsonl", [failure("http_error")])

    assert analyze_output_main([str(output), "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["documents"] == 3
    assert report["failure_types"] == {"http_error": 1}


def test_cli_rejects_a_file_that_is_not_scrape_site_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "other.jsonl"
    output.write_text('{"hello": "world"}\n', encoding="utf-8")

    with pytest.raises(SystemExit) as exit_info:
        analyze_output_main([str(output)])
    assert exit_info.value.code == 2
    assert "not a valid scrape-site file" in capsys.readouterr().err


def test_cli_names_the_bad_line_in_a_non_utf8_file(
    documents: list[Document], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "out.jsonl"
    write_jsonl_atomically(output, documents)
    with output.open("ab") as file:
        file.write(b"\xff\xfe garbage\n")

    with pytest.raises(SystemExit) as exit_info:
        analyze_output_main([str(output)])
    assert exit_info.value.code == 2
    assert "line 4" in capsys.readouterr().err


def test_cli_rejects_output_written_with_another_schema_version(
    documents: list[Document], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "out.jsonl"
    write_jsonl_atomically(
        output, [document.model_copy(update={"schema_version": "9.9.9"}) for document in documents]
    )

    with pytest.raises(SystemExit) as exit_info:
        analyze_output_main([str(output)])
    assert exit_info.value.code == 2
    assert "9.9.9" in capsys.readouterr().err
