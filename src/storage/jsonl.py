"""JSONL files: atomic writes and validated reads."""

import errno
import os
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel, ValidationError

from ..config.storage import FAILURE_LOG_SUFFIX, FILE_ENCODING, TEMPORARY_FILE_SUFFIX


# Write a temporary file, fsync, then rename: a crash or Ctrl-C leaves the old file or the
# new one, never half of one.
def write_jsonl_atomically(path: Path, records: Iterable[BaseModel]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = _temporary_path(path)
    written = 0
    try:
        with temporary_path.open("w", encoding=FILE_ENCODING, newline="\n") as file:
            for record in records:
                file.write(record.model_dump_json() + "\n")
                written += 1
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_path, path)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise
    return written


# Checked before crawling, so a long crawl never fails at the final write.
def ensure_writable(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_dir():
        raise IsADirectoryError(errno.EISDIR, "is a directory", str(path))
    temporary_path = _temporary_path(path)
    temporary_path.touch()
    temporary_path.unlink()


def read_jsonl[Model: BaseModel](path: Path, model: type[Model]) -> list[Model]:
    with path.open("rb") as file:
        return [
            _parse_line(model, line, line_number)
            for line_number, line in enumerate(file, start=1)
            if line.strip()
        ]


def default_failure_log_path(output_path: Path) -> Path:
    return output_path.with_name(output_path.stem + FAILURE_LOG_SUFFIX)


def _parse_line[Model: BaseModel](model: type[Model], line: bytes, line_number: int) -> Model:
    try:
        return model.model_validate_json(line)
    except ValidationError as exc:
        raise ValueError(f"line {line_number}: {exc.errors()[0]['msg']}") from exc


def _temporary_path(path: Path) -> Path:
    return path.with_name(path.name + TEMPORARY_FILE_SUFFIX)
