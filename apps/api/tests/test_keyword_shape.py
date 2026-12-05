"""A keyword is a word or a short phrase - at most six words - never a pasted passage.

Regression, 2026-11-04: the keywords-only "Data Science" project held 200 "keywords" that were
comma-separated fragments of an encyclopaedia article, so its lesson drifted ("Bock beer"). That
content was the expected consequence of accepting malformed input in a general-knowledge lesson, not
a grounding defect. The rule is applied to each entry on its own, in the domain and again at the API
(a request that skipped the web form's check is refused the same way)."""

from __future__ import annotations

import pytest

from edutoon.domain.topic_tree import (
    KEYWORD_PHRASE_MESSAGE,
    MAX_KEYWORD_WORDS,
    InvalidKeywordError,
    keyword_entries_over_word_limit,
    normalise_user_keywords,
)

PASSAGE = "The brewing process produces a dark lager known as bock beer"  # 11 words
SIX = "one two three four five six"
SEVEN = "one two three four five six seven"
ARTICLE = (
    "Data science is an interdisciplinary academic field that uses statistics, scientific "
    "computing, scientific methods, processing, scientific visualization, algorithms and systems "
    "to extract or extrapolate knowledge and insights from potentially noisy, structured or "
    "unstructured data."
)


def _clean(raw: list[str]) -> list[str]:
    return normalise_user_keywords(raw, max_keywords=500, max_length=120)


def test_the_limit_is_six_words_and_the_message_is_the_owners():
    assert MAX_KEYWORD_WORDS == 6
    assert KEYWORD_PHRASE_MESSAGE == (
        "EduToon Keywords Only accepts keywords and short phrases, not paragraphs or article "
        "passages. If you want to create a lesson from existing content, upload your PDF instead."
    )


@pytest.mark.parametrize(
    "keyword",
    ["Photosynthesis", "Systematic investment plan", SIX, "  Systematic   investment  plan "],
)
def test_a_word_a_short_phrase_and_the_six_word_boundary_are_accepted(keyword):
    assert _clean([keyword]) == [" ".join(keyword.split())]


def test_a_seven_word_entry_is_refused_not_shortened():
    with pytest.raises(InvalidKeywordError) as raised:
        _clean([SEVEN])
    assert raised.value.entries == (SEVEN,)
    assert KEYWORD_PHRASE_MESSAGE in str(raised.value)


def test_an_eleven_word_sentence_and_a_long_passage_are_refused_with_the_helpful_message():
    for entry in (PASSAGE, ARTICLE):
        with pytest.raises(InvalidKeywordError) as raised:
            _clean([entry])
        assert KEYWORD_PHRASE_MESSAGE in str(raised.value)  # not merely "too long"
        assert raised.value.entries == (entry,)


def test_the_limit_is_per_entry_not_for_the_whole_input():
    # Twelve words in all, but six each: fine.
    other = "alpha beta gamma delta epsilon zeta"
    assert _clean([SIX, other]) == [SIX, other]
    many = [f"keyword number {i}" for i in range(100)]  # 300 words in all
    assert len(_clean(many)) == 100


def test_several_valid_keywords_are_all_accepted():
    # The web app splits typed text at commas, semicolons and new lines before sending a list.
    assert _clean(["Logic gates", "Boolean algebra", "Flip-flops"]) == [
        "Logic gates",
        "Boolean algebra",
        "Flip-flops",
    ]


def test_mixed_valid_and_invalid_entries_are_refused_together_and_every_bad_one_is_named():
    entries = ["Photosynthesis", PASSAGE, "Chlorophyll", SEVEN]
    with pytest.raises(InvalidKeywordError) as raised:
        _clean(entries)
    assert raised.value.entries == (PASSAGE, SEVEN)  # the valid ones are not blamed
    assert keyword_entries_over_word_limit(entries) == [PASSAGE, SEVEN]


def test_many_bad_entries_are_all_in_the_data_though_the_message_names_a_few():
    entries = [f"{SEVEN} {i}" for i in range(12)]
    with pytest.raises(InvalidKeywordError) as raised:
        _clean(entries)
    assert len(raised.value.entries) == 12
    assert "and 7 more" in str(raised.value)


def test_the_character_limit_still_applies_to_a_single_long_word():
    with pytest.raises(InvalidKeywordError, match="limit is 20"):
        normalise_user_keywords(["x" * 21], max_keywords=5, max_length=20)
