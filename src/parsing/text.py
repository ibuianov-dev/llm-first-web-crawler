import copy
import re

from bs4 import Tag

from ..config.extraction import (
    BLOCK_TAGS,
    BOILERPLATE_CLASS_PREFIXES,
    NOISE_TAGS,
    TABLE_CELL_TAGS,
    TEASER_PROBE_LENGTH,
    ZERO_WIDTH_CHARS,
)

_ZERO_WIDTH = re.compile(f"[{ZERO_WIDTH_CHARS}]")
_BOILERPLATE_CLASS = re.compile("|".join(map(re.escape, BOILERPLATE_CLASS_PREFIXES)), re.IGNORECASE)


def collapse_whitespace(text: str) -> str:
    return " ".join(_ZERO_WIDTH.sub("", text).split())


def clean_text(text: str) -> str:
    lines = (collapse_whitespace(line) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def attr(tag: Tag | None, name: str) -> str | None:
    value = tag.get(name) if tag else None
    if isinstance(value, list):
        return " ".join(value)
    return value


def node_text(tag: Tag | None) -> str | None:
    if tag is None:
        return None
    return collapse_whitespace(tag.get_text()) or None


def html_to_text(node: Tag) -> str:
    detached_copy = copy.copy(node)
    _remove_noise(detached_copy)
    _separate_table_cells(detached_copy)
    _put_blocks_on_own_lines(detached_copy)
    return clean_text(detached_copy.get_text())


def remove_repeated_teaser(text: str, probe_length: int = TEASER_PROBE_LENGTH) -> str:
    original_positions = [index for index, char in enumerate(text) if not char.isspace()]
    compact = "".join(text[index] for index in original_positions)
    if len(compact) < probe_length * 2:
        return text
    repeat_start = compact.find(compact[:probe_length], 1)
    if repeat_start == -1:
        return text
    teaser = compact[:repeat_start]
    if not compact[repeat_start:].startswith(teaser):
        return text
    return text[original_positions[repeat_start] :]


def _remove_noise(node: Tag) -> None:
    for tag in [*node.find_all(list(NOISE_TAGS)), *node.find_all(_is_boilerplate)]:
        removed_with_ancestor = tag.decomposed
        if not removed_with_ancestor:
            tag.decompose()


def _separate_table_cells(node: Tag) -> None:
    for cell in node.find_all(list(TABLE_CELL_TAGS)):
        cell.append(" ")


def _put_blocks_on_own_lines(node: Tag) -> None:
    for line_break in node.find_all("br"):
        line_break.replace_with("\n")
    for block in node.find_all(list(BLOCK_TAGS)):
        block.insert_before("\n")
        block.insert_after("\n")


def _is_boilerplate(tag: Tag) -> bool:
    return _is_hidden(tag) or _has_boilerplate_class_or_id(tag)


def _is_hidden(tag: Tag) -> bool:
    return tag.has_attr("hidden") or attr(tag, "aria-hidden") == "true"


def _has_boilerplate_class_or_id(tag: Tag) -> bool:
    tokens = [*tag.get_attribute_list("class"), attr(tag, "id")]
    return any(_BOILERPLATE_CLASS.match(token) for token in tokens if token)
