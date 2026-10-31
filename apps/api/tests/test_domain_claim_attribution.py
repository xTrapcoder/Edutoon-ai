"""``domain.claim_attribution``: a claim must not take its predicate from a sentence about something
else.

The first group is the exact failure of the Mode C run (2026-10-31): a six-page mutual-funds guide,
page 4, and the two exit-load claims the local judge approved although the page says those things
of the expense ratio (or does not say them). The page text and both claims are copied from that
run's database. The other groups are the same mistake in other subjects, and the legitimate
claims the rule must leave alone.
"""

from __future__ import annotations

import pytest

from edutoon.domain.claim_attribution import (
    attribute,
    source_units,
    splice_rationale,
    spliced_claim,
)

COSTS_PAGE = (
    "3 Costs of investing\n"
    "The expense ratio is the annual fee a fund charges to cover its running costs, shown as a\n"
    "percentage of the fund's assets. A higher expense ratio reduces the return an investor "
    "receives.\n"
    "Some funds charge an exit load, a fee taken when units are sold within a set period "
    "after they were bought."
)

# --- the two statements of Blocker B, word for word --------------------------------------------

EXIT_LOAD_PERCENTAGE = (
    "The exit load is a percentage of the fund's assets and is deducted when units are sold."
)
EXIT_LOAD_REDUCES = "Exit loads reduce the return an investor receives upon selling their units."


@pytest.mark.parametrize("claim", [EXIT_LOAD_PERCENTAGE, EXIT_LOAD_REDUCES])
def test_the_two_exit_load_statements_of_mode_c_are_spliced_from_the_expense_ratio(claim):
    found = spliced_claim(claim, [COSTS_PAGE])

    assert found is not None
    assert found.subject == ("exit", "load")
    assert "expense" in found.donor_subject and "ratio" in found.donor_subject
    # What it borrowed is what the page says of the expense ratio.
    assert set(found.borrowed) & {"percentage", "asset", "reduce", "return"}


def test_the_percentage_claim_is_not_rescued_by_the_words_every_sentence_shares():
    """Half its words (fund, unit, sold) are in the exit-load sentence, so a plain share of words
    scores 0.57; the two that say something, percentage and assets, are in the other sentence."""
    found = attribute(EXIT_LOAD_PERCENTAGE, [COSTS_PAGE])

    assert found is not None
    assert 0.5 <= found.coverage < 0.75
    assert found.spliced
    assert "percentage" in found.missing and "deducted" in found.missing


def test_the_rationale_says_what_was_borrowed_and_from_what():
    found = spliced_claim(EXIT_LOAD_REDUCES, [COSTS_PAGE])
    assert found is not None

    text = splice_rationale("Passage [1] mentions an exit load.", found)

    assert text.startswith("Passage [1] mentions an exit load.")
    assert "'exit load'" in text and "expense ratio" in text
    assert "only partly supported" in text


# --- what the same page does say, which must stay supported ------------------------------------


@pytest.mark.parametrize(
    "claim",
    [
        "The expense ratio is the annual fee a fund charges to cover its running costs.",
        "A higher expense ratio reduces the return an investor receives.",
        "The expense ratio is shown as a percentage of the fund's assets.",
        "An exit load is a fee charged when units are sold within a set period.",
        "Some funds charge an exit load, a fee taken when units are sold.",
    ],
)
def test_claims_the_page_does_state_about_their_own_subject_are_not_spliced(claim):
    assert spliced_claim(claim, [COSTS_PAGE]) is None


# --- the same mistake with other subjects ------------------------------------------------------

TYPES_PAGE = (
    "Equity funds invest mainly in company shares and aim for long-term growth.\n"
    "Debt funds invest mainly in bonds and other fixed-income securities and aim for "
    "steadier income.\n"
    "Hybrid funds invest in a mix of shares and bonds."
)


@pytest.mark.parametrize(
    "claim",
    [
        "Debt funds invest mainly in company shares and aim for long-term growth.",
        "Equity funds invest mainly in bonds and aim for steadier income.",
        "Hybrid funds aim for steadier income and invest mainly in fixed-income securities.",
    ],
)
def test_a_subject_given_another_subjects_predicate_is_spliced(claim):
    found = spliced_claim(claim, [TYPES_PAGE])

    assert found is not None, claim


@pytest.mark.parametrize(
    "claim",
    [
        "Equity funds invest mainly in company shares and aim for long-term growth.",
        "Debt funds invest mainly in bonds and other fixed-income securities.",
        "Hybrid funds invest in a mix of shares and bonds.",
    ],
)
def test_each_type_stated_about_itself_is_not_spliced(claim):
    assert spliced_claim(claim, [TYPES_PAGE]) is None


def test_a_property_of_one_planet_given_to_another_is_spliced():
    page = (
        "Mercury is the smallest planet and orbits closest to the Sun. "
        "Jupiter is the largest planet and has a great red spot that is a storm."
    )

    assert (
        spliced_claim("Mercury is the largest planet and has a great red spot.", [page]) is not None
    )
    assert spliced_claim("Jupiter is the largest planet and has a great red spot.", [page]) is None


# --- a subject introduced in one sentence and described in the next ----------------------------


def test_a_sentence_that_opens_with_a_pronoun_belongs_to_the_one_before_it():
    page = (
        "The net asset value, or NAV, is the value of one unit of the fund. It is calculated by "
        "dividing the fund's total assets minus its liabilities by the number of units outstanding."
    )

    assert source_units([page]) == [page]
    claim = "NAV is calculated by dividing the fund's total assets minus liabilities by the units."
    assert spliced_claim(claim, [page]) is None


def test_a_sentence_that_continues_a_sequence_belongs_to_the_one_before_it():
    page = (
        "Magma is molten rock that is still underground. "
        "Once it reaches the surface it is called lava."
    )

    assert spliced_claim("Magma becomes lava once it reaches the surface.", [page]) is None


# --- a summary that names what its other sentences are about is not a splice -------------------


def test_a_summary_that_names_the_topic_of_its_other_sentences_is_not_a_splice():
    page = (
        "Blood makes two circuits. The pulmonary circuit carries blood to the lungs and back. "
        "The systemic circuit carries blood to the rest of the body."
    )

    assert spliced_claim("Blood makes two circuits: pulmonary and systemic.", [page]) is None


# --- things this rule does not judge ------------------------------------------------------------


def test_nothing_is_judged_without_passages_or_with_a_subject_the_source_lacks():
    assert attribute("The exit load is a fee.", []) is None
    assert attribute("Cryptocurrency is volatile.", [COSTS_PAGE]) is None


def test_a_heading_line_is_not_read_as_a_sentence_about_the_subject():
    units = source_units(["3 Costs of investing\nThe expense ratio is a fee. It is yearly."])

    assert units == ["The expense ratio is a fee. It is yearly."]


def test_a_possessive_and_a_plural_are_the_same_word_as_their_plain_form():
    page = "A mutual fund holds many securities. The fund's securities are spread across companies."

    assert spliced_claim("Mutual funds hold many security spread across companies.", [page]) is None
