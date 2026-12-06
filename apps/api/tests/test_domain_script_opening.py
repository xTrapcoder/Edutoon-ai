"""``domain/script_opening.py`` - pure."""

from __future__ import annotations

from edutoon.domain.script_opening import (
    BARE_OPENING,
    has_opening,
    main_titles,
    opening_text,
)


def test_the_opening_names_the_lessons_subject_in_the_owners_titles():
    assert opening_text(["Cell Division"]) == "In this lesson, we will learn about Cell Division."
    assert opening_text(["Mitosis", "Meiosis"]) == (
        "In this lesson, we will learn about Mitosis and Meiosis."
    )
    assert opening_text(["Rivers", "Dams", "Deltas"]) == (
        "In this lesson, we will learn about Rivers, Dams and Deltas."
    )
    assert opening_text(["Rivers", "Dams", "Deltas", "Floods"]) == (
        "In this lesson, we will learn about Rivers, Dams, Deltas and more."
    )
    assert opening_text([]) == BARE_OPENING


def test_main_topics_name_the_lesson_and_all_do_when_none_is_marked():
    assert main_titles([("Fractions.", True), ("Adding Fractions", False)]) == ["Fractions"]
    assert main_titles([("Tides", False), ("  Tides ", False), ("Waves", False)]) == [
        "Tides",
        "Waves",
    ]


def test_a_script_that_already_announces_its_subject_has_an_opening():
    titles = ["Cell Division"]
    assert has_opening("Today, we will learn about cell division. It has stages.", titles)
    assert has_opening("Welcome to this lesson on how cells divide.", titles)


def test_a_script_that_starts_on_a_fact_or_greets_without_a_subject_has_none():
    titles = ["Solar Power"]
    assert not has_opening("Solar power does not generate electricity at night.", titles)
    assert not has_opening("Welcome, everyone. Let us begin.", titles)
    assert not has_opening("", titles)
    assert not has_opening("Today, we will learn about volcanoes.", titles)
