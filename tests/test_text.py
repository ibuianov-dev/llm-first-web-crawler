import time

from bs4 import BeautifulSoup

from src.parsing.text import (
    attr,
    clean_text,
    collapse_whitespace,
    html_to_text,
    node_text,
    remove_repeated_teaser,
)


def test_collapse_whitespace_removes_zero_width_and_extra_spaces() -> None:
    assert (
        collapse_whitespace(" a\N{ZERO WIDTH SPACE} b \t\n c\N{ZERO WIDTH NO-BREAK SPACE} ")
        == "a b c"
    )


def test_clean_text_keeps_one_line_per_paragraph() -> None:
    assert clean_text("  first  line \n\n\n second\tline  \n  ") == "first line\nsecond line"


LONG_DESCRIPTION = " ".join(
    f"Sentence {number} of a long book description that keeps going." for number in range(12)
)


def test_remove_repeated_teaser_keeps_only_the_full_text() -> None:
    teaser = LONG_DESCRIPTION[:375]
    assert remove_repeated_teaser(f"{teaser} {LONG_DESCRIPTION}") == LONG_DESCRIPTION


def test_remove_repeated_teaser_removes_a_short_description_shown_twice() -> None:
    short = "A short description that the site shows twice in full."
    assert remove_repeated_teaser(f"{short} {short}") == short


def test_remove_repeated_teaser_leaves_ordinary_text_alone() -> None:
    text = "The cat sat on the mat for a long time. Then the cat sat on the mat again, happily."
    assert remove_repeated_teaser(text) == text


def test_remove_repeated_teaser_keeps_an_opening_that_genuinely_repeats() -> None:
    text = "The quick brown fox jumps over the lazy dog. " * 3
    assert remove_repeated_teaser(text) == text


def test_html_to_text_drops_noise_and_boilerplate() -> None:
    html = """
        <div>
          <nav>menu</nav>
          <p>Keep   this</p>
          <div class="sidebar-left">drop</div>
          <div class="has-sidebar">keep wrapper</div>
          <div aria-hidden="true">drop hidden</div>
          <script>drop()</script>
          <table><tr><td>k</td><td>v</td></tr></table>
          <p>one<br>two</p>
        </div>
    """
    container = BeautifulSoup(html, "lxml").div
    assert container is not None
    assert html_to_text(container) == "Keep this\nkeep wrapper\nk v\none\ntwo"


def test_html_to_text_does_not_modify_the_original_tree() -> None:
    soup = BeautifulSoup("<div><script>x</script><p>text</p></div>", "lxml")
    container = soup.div
    assert container is not None
    html_to_text(container)
    assert soup.script is not None


def test_attr_and_node_text_handle_missing_elements() -> None:
    soup = BeautifulSoup('<p class="a b" lang="en">  hi  there </p>', "lxml")
    assert attr(soup.p, "lang") == "en"
    assert attr(soup.p, "class") == "a b"
    assert attr(soup.p, "missing") is None
    assert attr(None, "lang") is None
    assert node_text(soup.p) == "hi there"
    assert node_text(None) is None


def test_remove_repeated_teaser_ignores_whitespace_differences() -> None:
    full_text = f"Jefferson's Secret Six , the little-known story. {LONG_DESCRIPTION}"
    teaser = f"Jefferson's Secret Six ,the little-known story. {LONG_DESCRIPTION[:330]}"
    assert remove_repeated_teaser(f"{teaser} {full_text}") == full_text


def test_control_and_direction_override_characters_are_removed() -> None:
    raw = "nul\x00here bell\x07 esc\x1b[31m red \N{RIGHT-TO-LEFT OVERRIDE}evil\N{SOFT HYPHEN}ly"
    assert clean_text(raw) == "nulhere bell esc[31m red evilly"


def test_html_to_text_is_fast_on_deeply_nested_markup() -> None:
    depth = 20_000
    html = "<div>" * depth + "<p>deep text</p>" + "</div>" * depth
    container = BeautifulSoup(html, "lxml").div
    assert container is not None

    started = time.monotonic()
    assert html_to_text(container) == "deep text"
    assert time.monotonic() - started < 2
