"""The word budget (``domain.script_budget``): pure arithmetic, no database."""

from __future__ import annotations

import pytest

from edutoon.domain.script_budget import (
    ms_to_words,
    plan_word_budget,
    planned_target_ms,
    planning_tolerance,
    topic_order,
    topics_without_text,
    words_to_ms,
)
from edutoon.domain.script_words import word_limit_target_ms

WPM = 135


def test_words_and_milliseconds_round_trip_without_losing_a_word():
    for words in (0, 1, 22, 135, 499, 500, 501, 937):
        assert ms_to_words(words_to_ms(words, WPM), WPM) in (words - 1, words)
    # 500 words at 135 wpm, in whole milliseconds, is what the limit allows.
    assert words_to_ms(500, WPM) == 222_222
    assert word_limit_target_ms(500, WPM) == 222_222


def test_arithmetic_refuses_nonsense():
    with pytest.raises(ValueError):
        words_to_ms(-1, WPM)
    with pytest.raises(ValueError):
        ms_to_words(1, 0)


def test_the_budget_reserves_the_opening_and_closing_first():
    budget = plan_word_budget(limit=500, opening_words=22, closing_words=18)
    assert (budget.reserved_words, budget.body_words) == (40, 460)
    assert plan_word_budget(limit=30, opening_words=22, closing_words=18).body_words == 0


def test_a_long_target_is_planned_for_the_limit_and_a_short_one_as_asked():
    eight_minutes = 480_000
    assert planned_target_ms(eight_minutes, 500, WPM) == 222_222
    assert planned_target_ms(120_000, 500, WPM) == 120_000  # never padded to fill the limit


def test_there_is_no_slack_when_the_limit_bounds_the_plan():
    assert planning_tolerance(480_000, 500, WPM, 0.15) == 0.0
    assert planning_tolerance(120_000, 500, WPM, 0.15) == 0.15


def test_topics_the_cut_took_out_are_found_in_their_original_order():
    before = ["a", "b", "b", "c", "d"]
    assert topics_without_text(before, ["a", "b"]) == ("c", "d")
    assert topics_without_text(before, before) == ()
    assert topics_without_text([], ["a"]) == ()


def test_the_topics_of_a_script_in_order_of_first_appearance():
    assert topic_order(["x", None, "y", "x", "z"]) == ["x", "y", "z"]
