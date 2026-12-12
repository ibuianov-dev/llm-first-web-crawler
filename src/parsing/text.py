"""Text cleaning: HTML to plain text, whitespace, invisible characters, repeated teasers."""

import re
from collections.abc import Iterator

from bs4 import Tag
from bs4.element import CData, NavigableString, PageElement

from ..config.extraction import (
    BLOCK_TAGS,
    BOILERPLATE_CLASS_PREFIXES,
    INVISIBLE_CHARACTER_RANGES,
    NOISE_TAGS,
    TABLE_CELL_TAGS,
    TEASER_MIN_CUT_LENGTH,
    TEASER_PROBE_LENGTH,
)

# Control, zero-width and bidirectional characters are invisible to readers but not to a
# model, and can hide or reorder text.
_INVISIBLE = re.compile(
    "["
    + "".join(f"{re.escape(first)}-{re.escape(last)}" for first, last in INVISIBLE_CHARACTER_RANGES)
    + "]"
)
_BOILERPLATE_CLASS = re.compile("|".join(map(re.escape, BOILERPLATE_CLASS_PREFIXES)), re.IGNORECASE)


def collapse_whitespace(text: str) -> str:
    return " ".join(remove_invisible_characters(text).split())


def clean_text(text: str) -> str:
    lines = (collapse_whitespace(line) for line in remove_invisible_characters(text).splitlines())
    return "\n".join(line for line in lines if line)


def remove_invisible_characters(text: str) -> str:
    return _INVISIBLE.sub("", text)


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
    return clean_text("".join(_visible_text_pieces(node)))


# books.toscrape.com shows a teaser cut off mid-word, then the full text. Whitespace is
# ignored when matching because ~1% of teasers are spaced differently. A prefix shorter than
# min_cut_length counts only if the rest repeats it exactly, so a description that opens
# with a repeated sentence is left alone.
def remove_repeated_teaser(
    text: str,
    probe_length: int = TEASER_PROBE_LENGTH,
    min_cut_length: int = TEASER_MIN_CUT_LENGTH,
) -> str:
    original_positions = [index for index, char in enumerate(text) if not char.isspace()]
    compact = "".join(text[index] for index in original_positions)
    if len(compact) < probe_length * 2:
        return text
    repeat_start = compact.find(compact[:probe_length], 1)
    if repeat_start == -1:
        return text
    teaser, full_text = compact[:repeat_start], compact[repeat_start:]
    is_exact_repeat = full_text == teaser
    is_cut_teaser = len(teaser) >= min_cut_length and full_text.startswith(teaser)
    if not (is_exact_repeat or is_cut_teaser):
        return text
    return text[original_positions[repeat_start] :]


# One walk with an explicit stack instead of copying and pruning the tree: that was
# quadratic in nesting depth (20,000 nested divs took 7.3 s, now 0.03 s) and could hit the
# recursion limit.
def _visible_text_pieces(root: Tag) -> Iterator[str]:
    pending: list[PageElement | str] = [root]
    while pending:
        element = pending.pop()
        if isinstance(element, Tag):
            pending.extend(reversed(_pieces_inside(element)))
        elif type(element) in (str, NavigableString, CData):
            yield str(element)


def _pieces_inside(tag: Tag) -> list[PageElement | str]:
    if tag.name == "br":
        return ["\n"]
    kept_children: list[PageElement | str] = [
        child for child in tag.children if not _is_noise(child)
    ]
    # Block elements become line breaks so paragraphs stay apart; table cells get a space so
    # neighbouring columns don't run together.
    if tag.name in BLOCK_TAGS:
        return ["\n", *kept_children, "\n"]
    if tag.name in TABLE_CELL_TAGS:
        return [*kept_children, " "]
    return kept_children


def _is_noise(element: PageElement) -> bool:
    return isinstance(element, Tag) and (element.name in NOISE_TAGS or _is_boilerplate(element))


def _is_boilerplate(tag: Tag) -> bool:
    return _is_hidden(tag) or _has_boilerplate_class_or_id(tag)


def _is_hidden(tag: Tag) -> bool:
    return tag.has_attr("hidden") or attr(tag, "aria-hidden") == "true"


def _has_boilerplate_class_or_id(tag: Tag) -> bool:
    tokens = [*tag.get_attribute_list("class"), attr(tag, "id")]
    return any(_BOILERPLATE_CLASS.match(token) for token in tokens if token)
