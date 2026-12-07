"""The word limit's pure rules (``domain.script_words``): how words are counted - the one way,
shared with the web app - how a limit becomes a length, the cut that keeps a script's first
words and nothing else, and the final gate. No database, no model."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from edutoon.core.config import Settings
from edutoon.domain.script_words import (
    MAX_SCRIPT_WORDS,
    check_word_limit,
    count_script_words,
    count_words,
    effective_target_ms,
    is_word_limited,
    truncate_to_word_limit,
    word_limit_target_ms,
)

# --- counting: one method, shared with the web app ----------------------------------------------

NBSP = chr(0xA0)
NEL = chr(0x85)
ZERO_WIDTH_SPACE = chr(0x200B)
BOM = chr(0xFEFF)
IDEOGRAPHIC_SPACE = chr(0x3000)

# (text, words) - the same cases are asserted by the web app's ``script-model.test.ts`` (the file
# ``tests/data/word_count_cases.json`` is read by both), so the two cannot drift.
SHARED_CASES = Path(__file__).parent / "data" / "word_count_cases.json"


def test_the_shared_cases_hold_for_the_backend_counter():
    cases = json.loads(SHARED_CASES.read_text(encoding="utf-8"))
    assert len(cases) >= 10
    for case in cases:
        assert count_words(case["text"]) == case["words"], case["why"]


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("", 0),
        ("   \n\t ", 0),
        ("one", 1),
        ("one two", 2),
        ("  one   two\n\nthree\tfour  ", 4),
        (f"no{NBSP}break", 2),  # no-break space separates, as in JavaScript's \s
        (f"a{NEL}b", 1),  # U+0085 does not, as in JavaScript (Python's own split would)
        (f"a{ZERO_WIDTH_SPACE}b", 1),  # a zero-width space is not whitespace to either
        (f"x{BOM}y", 2),  # the byte order mark is whitespace to JavaScript
        (f"a{IDEOGRAPHIC_SPACE}b", 2),
        ("e.g. well-known 3.5 data-driven.", 4),
    ],
)
def test_count_words_counts_runs_of_non_whitespace(text, words):
    assert count_words(text) == words


def test_a_script_is_counted_passage_by_passage():
    # Two passages never merge into one word at a boundary.
    assert count_script_words(["ends", "starts here"]) == 3
    assert count_script_words([]) == 0


# --- the limit as a length ----------------------------------------------------------------------


def test_the_default_limit_is_five_hundred_words():
    assert MAX_SCRIPT_WORDS == 500
    assert Settings.model_fields["MAX_SCRIPT_WORDS"].default == 500


def test_a_word_limit_is_a_length_in_whole_milliseconds():
    assert word_limit_target_ms(500, 135) == 222_222
    assert word_limit_target_ms(135, 135) == 60_000
    with pytest.raises(ValueError):
        word_limit_target_ms(0, 135)
    with pytest.raises(ValueError):
        word_limit_target_ms(500, 0)


def test_the_planned_target_is_the_shorter_of_the_target_and_the_limit():
    eight_minutes = 480_000
    assert effective_target_ms(eight_minutes, 500, 135) == 222_222
    assert effective_target_ms(120_000, 500, 135) == 120_000
    assert is_word_limited(eight_minutes, 500, 135) is True
    assert is_word_limited(120_000, 500, 135) is False


# --- the final gate -----------------------------------------------------------------------------


def test_the_gate_passes_at_the_limit_and_fails_one_over():
    at_limit = ["word " * 250, "word " * 250]
    assert check_word_limit(at_limit, 500).within_limit is True
    assert check_word_limit(at_limit, 500).word_count == 500
    over = [*at_limit, "one"]
    check = check_word_limit(over, 500)
    assert (check.word_count, check.within_limit) == (501, False)


# --- the cut: the first words, in order, and nothing else ---------------------------------------


def numbered(count: int, start: int = 1) -> str:
    """``count`` distinct words, w1 w2 w3 ... so what was kept is checkable by eye."""
    return " ".join(f"w{n}" for n in range(start, start + count))


def test_exactly_the_limit_is_accepted_unchanged():
    texts = [numbered(300), numbered(200, 301)]
    cut = truncate_to_word_limit(texts, 500)
    assert cut.texts == tuple(texts)
    assert (cut.words_before, cut.words_after, cut.truncated) == (500, 500, False)
    assert cut.cut_passage is None and cut.passages_removed == 0


def test_one_word_over_loses_only_the_last_word():
    texts = [numbered(501)]
    cut = truncate_to_word_limit(texts, 500)
    assert cut.texts == (numbered(500),)
    assert cut.words_removed == 1 and cut.truncated is True


def test_650_words_keep_the_first_500_and_words_501_to_650_appear_nowhere():
    texts = [numbered(200), numbered(300, 201), numbered(150, 501)]
    cut = truncate_to_word_limit(texts, 500)
    joined = " ".join(cut.texts)
    assert count_script_words(cut.texts) == 500
    assert joined == numbered(500)
    assert not any(f"w{n}" in joined.split() for n in range(501, 651))
    assert cut.passages_removed == 1  # the whole third passage


def test_937_words_in_77_passages_keep_the_first_500_in_order():
    # The shape of the real draft: many short passages, one sentence each.
    sizes = [12] * 76 + [25]
    texts, n = [], 1
    for size in sizes:
        texts.append(numbered(size, n) + ".")
        n += size
    assert sum(sizes) == 937
    cut = truncate_to_word_limit(texts, 500)
    assert count_script_words(cut.texts) == 500
    assert " ".join(cut.texts).rstrip(".").split()[-1] == "w500"
    assert list(cut.texts[:-1]) == texts[: len(cut.texts) - 1]  # untouched, same order
    assert cut.words_before == 937 and cut.words_removed == 437


def test_nothing_is_reordered_summarised_or_added():
    texts = ["Alpha beta gamma.", "Delta epsilon.", "Zeta eta theta iota."]
    cut = truncate_to_word_limit(texts, 6)
    assert cut.texts == ("Alpha beta gamma.", "Delta epsilon.", "Zeta")
    assert set(" ".join(cut.texts).split()) <= set(" ".join(texts).split())


def test_the_cut_falls_after_the_500th_word_with_its_punctuation_kept():
    sentence = numbered(499) + " last, and then more words follow."
    cut = truncate_to_word_limit([sentence], 500)
    assert cut.texts == (numbered(499) + " last,",)  # the comma belongs to the word


def test_a_word_ending_the_limit_keeps_its_closing_quote_and_full_stop():
    cut = truncate_to_word_limit([numbered(499) + ' stop." Then more.'], 500)
    assert cut.texts[0].endswith('stop."')


def test_spacing_and_new_lines_before_the_cut_are_exactly_as_written():
    lf, tab = chr(10), chr(9)
    kept = f"One  two{lf}{lf}three{tab}four   five"
    cut = truncate_to_word_limit([kept + f"{lf}six seven"], 5)
    assert cut.texts == (kept,)  # no trailing whitespace


def test_no_word_is_ever_split():
    text = "alpha beta " + "x" * 40 + " gamma"
    for limit in (1, 2, 3, 4):
        kept = truncate_to_word_limit([text], limit).texts[0].split()
        assert kept == text.split()[:limit]


def test_non_breaking_spaces_end_a_word_the_way_the_counter_says():
    text = f"one{NBSP}two{NBSP}three"
    assert truncate_to_word_limit([text], 2).texts == (f"one{NBSP}two",)


def test_a_limit_that_falls_exactly_between_passages_drops_the_whole_next_one():
    cut = truncate_to_word_limit(["a b c", "d e f"], 3)
    assert cut.texts == ("a b c",)
    assert cut.cut_passage is None and cut.passages_removed == 1


def test_a_passage_with_no_words_after_the_cut_is_not_counted_as_removed_content():
    cut = truncate_to_word_limit(["a b", "c d", "   "], 4)
    assert cut.texts == ("a b", "c d") and cut.passages_removed == 0


def test_a_limit_below_one_is_refused():
    with pytest.raises(ValueError):
        truncate_to_word_limit(["a"], 0)


def test_truncation_is_deterministic_and_idempotent():
    texts = [numbered(321), numbered(400, 322)]
    once = truncate_to_word_limit(texts, 500)
    assert truncate_to_word_limit(texts, 500) == once
    again = truncate_to_word_limit(list(once.texts), 500)
    assert again.texts == once.texts and again.truncated is False
