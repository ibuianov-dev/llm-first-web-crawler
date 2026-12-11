import os
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel

from ..config.storage import FAILURE_LOG_SUFFIX, FILE_ENCODING, TEMPORARY_FILE_SUFFIX


def write_jsonl_atomically(path: Path, records: Iterable[BaseModel]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(path.name + TEMPORARY_FILE_SUFFIX)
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


def read_jsonl[Model: BaseModel](path: Path, model: type[Model]) -> list[Model]:
    with path.open(encoding=FILE_ENCODING) as file:
        return [model.model_validate_json(line) for line in file if line.strip()]


def default_failure_log_path(output_path: Path) -> Path:
    return output_path.with_name(output_path.stem + FAILURE_LOG_SUFFIX)
