"""Collection statistics for analyze-output, computed from documents and the failure log."""

import statistics
from collections import Counter
from collections.abc import Iterable, Mapping

from ..config.analytics import (
    DECIMALS,
    LABEL_WIDTH,
    TOP_TAGS,
    UNKNOWN_LANGUAGE,
    UPPER_PERCENTILE_QUANTILES,
)
from ..models.analytics import LengthStats, OutputReport
from ..models.crawl import FailureRecord
from ..models.document import Document


def build_report(documents: list[Document], failures: list[FailureRecord] | None) -> OutputReport:
    non_empty_hashes = [document.content_hash for document in documents if document.body_text]
    return OutputReport(
        documents=len(documents),
        duplicate_ids=len(documents) - len({document.id for document in documents}),
        duplicate_content=len(non_empty_hashes) - len(set(non_empty_hashes)),
        empty_bodies=sum(1 for document in documents if not document.body_text),
        with_metadata=sum(1 for document in documents if document.metadata is not None),
        word_count=length_stats([document.word_count for document in documents]),
        char_count=length_stats([document.char_count for document in documents]),
        total_reading_time_minutes=round(
            sum(document.reading_time_minutes for document in documents), DECIMALS
        ),
        content_types=_most_common(document.content_type for document in documents),
        languages=_most_common(document.language or UNKNOWN_LANGUAGE for document in documents),
        extraction_methods=_most_common(document.extraction_method for document in documents),
        crawl_depths=dict(sorted(Counter(document.crawl_depth for document in documents).items())),
        top_tags=_most_common((tag for document in documents for tag in document.tags), TOP_TAGS),
        failures=None if failures is None else len(failures),
        failure_types=_most_common(failure.error_type for failure in failures or []),
    )


def length_stats(values: list[int]) -> LengthStats:
    if not values:
        return LengthStats(mean=0, median=0, p90=0, min=0, max=0)
    return LengthStats(
        mean=round(statistics.fmean(values), DECIMALS),
        median=statistics.median(values),
        p90=round(_upper_percentile(values), DECIMALS),
        min=min(values),
        max=max(values),
    )


def render_report(report: OutputReport) -> str:
    sections = [
        _render_table(
            "Collection",
            {
                "documents": report.documents,
                "duplicate ids": report.duplicate_ids,
                "duplicate content": report.duplicate_content,
                "empty body_text": _count_and_share(report.empty_bodies, report.documents),
                "with metadata": _count_and_share(report.with_metadata, report.documents),
                "total reading time (min)": report.total_reading_time_minutes,
            },
        ),
        _render_table("Words per document", report.word_count.model_dump()),
        _render_table("Characters per document", report.char_count.model_dump()),
        _render_distribution("Content types", report.content_types, report.documents),
        _render_distribution("Languages", report.languages, report.documents),
        _render_distribution("Extraction methods", report.extraction_methods, report.documents),
        _render_distribution("Crawl depth", report.crawl_depths, report.documents),
        _render_distribution(f"Top {TOP_TAGS} tags", report.top_tags, report.documents),
    ]
    if report.failures is not None:
        sections.append(
            _render_distribution(
                f"Failures ({report.failures})", report.failure_types, report.failures
            )
        )
    return "\n\n".join(sections)


def _upper_percentile(values: list[int]) -> float:
    if len(values) == 1:
        return values[0]
    return statistics.quantiles(values, n=UPPER_PERCENTILE_QUANTILES, method="inclusive")[-1]


def _most_common(values: Iterable[str], limit: int | None = None) -> dict[str, int]:
    return dict(Counter(values).most_common(limit))


def _count_and_share(count: int, total: int) -> str:
    return f"{count} ({_percent(count, total)})"


def _percent(count: int, total: int) -> str:
    return f"{count / total:.{DECIMALS}%}" if total else "-"


def _render_distribution[Label](title: str, counts: Mapping[Label, int], total: int) -> str:
    rows: dict[Label | str, object] = {
        label: _count_and_share(count, total) for label, count in counts.items()
    }
    return _render_table(title, rows or {"none": 0})


def _render_table[Label](title: str, rows: Mapping[Label, object]) -> str:
    lines = [title, "-" * len(title)]
    lines += [f"{label!s:<{LABEL_WIDTH}} {value}" for label, value in rows.items()]
    return "\n".join(lines)
