from pathlib import Path

import pytest

from src.models.crawl import QueuedUrl
from src.storage.jsonl import default_failure_log_path, read_jsonl, write_jsonl_atomically


def records(count: int) -> list[QueuedUrl]:
    return [QueuedUrl(url=f"https://example.com/{index}", depth=index) for index in range(count)]


def test_written_records_read_back_one_per_line(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "out.jsonl"

    assert write_jsonl_atomically(path, records(3)) == 3
    assert len(path.read_text(encoding="utf-8").splitlines()) == 3
    assert read_jsonl(path, QueuedUrl) == records(3)


def test_writing_replaces_the_previous_file(tmp_path: Path) -> None:
    path = tmp_path / "out.jsonl"
    write_jsonl_atomically(path, records(5))
    write_jsonl_atomically(path, records(2))

    assert read_jsonl(path, QueuedUrl) == records(2)


def test_failed_write_keeps_the_old_file_and_removes_the_temporary_one(tmp_path: Path) -> None:
    path = tmp_path / "out.jsonl"
    write_jsonl_atomically(path, records(2))

    def breaks_halfway():
        yield from records(1)
        raise RuntimeError("crawl crashed")

    with pytest.raises(RuntimeError):
        write_jsonl_atomically(path, breaks_halfway())

    assert read_jsonl(path, QueuedUrl) == records(2)
    assert list(tmp_path.iterdir()) == [path]


def test_non_ascii_text_is_written_as_utf8(tmp_path: Path) -> None:
    path = tmp_path / "out.jsonl"
    write_jsonl_atomically(path, [QueuedUrl(url="https://example.com/£", depth=0)])

    assert "£" in path.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("output", "expected"),
    [("output.jsonl", "output.failures.jsonl"), ("data/run", "data/run.failures.jsonl")],
)
def test_failure_log_sits_next_to_the_output(output: str, expected: str) -> None:
    assert default_failure_log_path(Path(output)) == Path(expected)
