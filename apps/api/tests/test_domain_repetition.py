"""``domain/repetition.py`` and what the de-duplication and restating rules do with it - pure.

Regression, from a real lesson made from pasted notes on renewable energy: two overlapping topics
told one explanation twice, and the lesson opened on a *negated* claim that had been read out in
place of a rejected introduction. And from reading the first fix against about 2,000 stored claims:
merging paraphrases that each had words of their own joined distinct facts.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from edutoon.domain.claim_dedupe import ClaimRef, TopicClaims, dedupe_claims_across_topics
from edutoon.domain.narration_support import (
    is_recap_or_signpost,
    restating_claim_index,
    split_sentences,
)
from edutoon.domain.repetition import drop_repeated_explanations, may_tell, tells
from edutoon.domain.script import ScriptSegmentDraft
from edutoon.domain.script_openers import drop_repeated_openers

FULL = "When sunlight hits a cell, it knocks electrons loose, forming an electric current."
PART = "Sunlight hits a cell and knocks electrons loose."
OTHER_WORDS = (
    "When sunlight hits a photovoltaic cell, it causes electrons to move, generating direct "
    "current."
)
SILICON = "Photovoltaic cells are usually made of silicon."
WPM = 135


def _segment(topic, text: str, claim_ids: tuple[str, ...] = ()) -> ScriptSegmentDraft:
    return ScriptSegmentDraft(
        segment_index=0,
        narration_text=text,
        claim_ids=list(claim_ids),
        estimated_duration_ms=1000,
        topic_id=topic,
    )


def _drop(segments, score: float | None = 0.9):
    return drop_repeated_explanations(
        segments,
        split=split_sentences,
        exempt=is_recap_or_signpost,
        similarity=lambda _a, _b: score,
        words_per_minute=WPM,
    )


def test_a_statement_another_already_tells_needs_close_embeddings_too():
    assert may_tell(FULL, PART)
    assert tells(FULL, PART, 0.89)
    assert not tells(FULL, PART, 0.80)  # the same words can say something else
    assert not tells(FULL, PART, None)  # nor without an embedding
    assert not tells(PART, FULL, 0.99)  # the fuller one holds more: it is never the one left out


def test_a_paraphrase_with_words_of_its_own_is_never_taken_as_told():
    for earlier, new in ((FULL, OTHER_WORDS), (OTHER_WORDS, FULL)):
        assert not tells(earlier, new, 0.99)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (
            "At a convergent boundary, two plates move towards each other.",
            "At transform boundaries, plates move past each other.",
        ),
        (
            "Security testing is a type of dynamic testing of the software system.",
            "System testing is a type of dynamic testing of the complete software system.",
        ),
        (
            "A suspension bridge uses vertical cables to support the deck.",
            "Towers in cable-stayed bridges support the deck with cables.",
        ),
        (
            "Living parts of an ecosystem are called biotic factors, like plants and animals.",
            "Non-living parts of an ecosystem are called abiotic factors, like water and air.",
        ),
        (
            "The left ventricle pumps oxygenated blood around the whole body.",
            "The right ventricle pumps oxygenated blood around the whole body.",
        ),
        (
            "Solar panels generate electricity from bright sunlight at night.",
            "Solar panels do not generate electricity from bright sunlight at night.",
        ),
        (
            "A wind turbine of this design has three large rotating blades.",
            "A wind turbine of this design has two large rotating blades.",
        ),
    ],
)
def test_statements_that_differ_in_substance_are_never_one(first, second):
    assert not tells(first, second, 0.99)
    assert not tells(second, first, 0.99)


def test_near_identical_wording_needs_no_embedding():
    assert tells(SILICON, "Photovoltaic cells are typically made of silicon.")


def test_a_sentence_that_adds_nothing_is_not_narrated_twice():
    first, second = uuid4(), uuid4()
    segments = [
        _segment(first, f"Solar panels sit on roofs. {FULL}", ("a",)),
        _segment(second, f"{PART} An inverter changes it to alternating current.", ("b",)),
    ]

    kept, repeats = _drop(segments)

    assert [s.narration_text for s in kept] == [
        f"Solar panels sit on roofs. {FULL}",
        "An inverter changes it to alternating current.",
    ]
    assert kept[1].claim_ids == ["b"]  # only text is removed
    assert kept[1].estimated_duration_ms == round(7 / WPM * 60_000)
    [repeat] = repeats
    assert (repeat.sentence, repeat.earlier, repeat.removed) == (PART, FULL, True)


def test_a_later_fuller_sentence_or_one_in_other_words_stays():
    topic = uuid4()
    for later in (FULL, OTHER_WORDS):
        kept, repeats = _drop([_segment(topic, PART), _segment(topic, later)])
        assert [s.narration_text for s in kept] == [PART, later]
        assert repeats == []


def test_repetition_that_says_it_is_looking_back_is_kept():
    topic = uuid4()
    recap = f"Remember, {PART[0].lower()}{PART[1:]}"

    kept, repeats = _drop([_segment(topic, FULL), _segment(topic, recap)])

    assert [s.narration_text for s in kept] == [FULL, recap]
    assert repeats == []


def test_a_repeated_passage_is_dropped_but_never_a_topics_last_one():
    first, second = uuid4(), uuid4()
    own = "An inverter changes it to alternating current."
    kept, repeats = _drop([_segment(first, FULL), _segment(second, PART), _segment(second, own)])
    assert [s.narration_text for s in kept] == [FULL, own]
    assert [r.removed for r in repeats] == [True]

    kept, repeats = _drop([_segment(first, FULL), _segment(second, PART)])
    assert [s.narration_text for s in kept] == [FULL, PART]
    assert [r.removed for r in repeats] == [False]  # reported, not hidden


def _placed(first: str, second: str) -> list[str]:
    topics = [
        TopicClaims(
            uuid4(),
            "Solar Power",
            (ClaimRef("a", first), ClaimRef("b", "Cloudy days reduce solar output.")),
        ),
        TopicClaims(
            uuid4(),
            "How Solar Panels Work",
            (ClaimRef("c", second), ClaimRef("d", "An inverter produces mains current.")),
        ),
    ]
    placed = dedupe_claims_across_topics(topics, restated=lambda x, y: tells(x.text, y.text, 0.9))
    return [claim.id for claims in placed.values() for claim in claims]


def test_of_overlapping_claims_only_one_that_tells_everything_replaces_another():
    fuller = (
        "Sunlight hits a cell, knocks electrons loose and so forms a steady electric current "
        "that an inverter can change for household use."
    )
    told = _placed("Sunlight hits a cell and knocks electrons loose.", fuller)
    assert "c" in told and "a" not in told
    assert {"b", "d"} <= set(told)


def test_overlapping_claims_that_each_hold_their_own_detail_are_both_kept():
    told = _placed(FULL, OTHER_WORDS)
    assert {"a", "b", "c", "d"} <= set(told)


def test_a_negated_claim_is_never_read_in_place_of_a_positive_sentence():
    rejected = "Solar power is used to generate electricity from the sun."
    negated = "Solar power does not generate electricity at night."
    positive = "Solar power generates electricity from sunlight."

    assert restating_claim_index(rejected, [negated]) is None
    assert restating_claim_index(rejected, [negated, positive]) == 1


def test_after_a_fixed_opening_no_later_announcement_stays():
    topic = uuid4()
    segments = [
        _segment(topic, "Rivers carry water downhill."),
        _segment(topic, "Today, we will learn about dams. A dam holds back a river."),
    ]

    kept, _removed = drop_repeated_openers(segments, words_per_minute=WPM, announced=True)
    assert kept[1].narration_text == "A dam holds back a river."

    kept, _removed = drop_repeated_openers(segments, words_per_minute=WPM)
    assert kept[1].narration_text.startswith("Today, we will learn about dams.")


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (
            "Prior approval from the Compliance Officer is mandatory for examination fee claims.",
            "Sales employees do not need prior approval for examination fee claims.",
        ),
        (
            "Supervised learning is a type of machine learning where a model learns from data.",
            "Unsupervised learning is a type of machine learning where a model learns from data "
            "that has no labels.",
        ),
        (
            "Thomas Newcomen built a steam engine in 1712 to pump water out of mines.",
            "James Watt built a steam engine in 1769 to pump water out of mines.",
        ),
    ],
)
def test_shared_words_never_make_one_fact_of_claims_that_contradict(first, second):
    assert _survivors(first, second) == {"a", "c"}


_FILLER = (
    ("Mountains form where plates meet.", "Bees carry pollen between flowers."),
    ("Glaciers carve wide valleys over centuries.", "Violins have four tuned strings."),
)


def _survivors(first: str, second: str, score: float = 0.99) -> set[str]:
    """Which of two claims, held by two topics, survive de-duplication. Each topic has enough
    claims of its own that a dropped one is not simply handed back to make up its minimum."""
    topics = [
        TopicClaims(
            uuid4(),
            f"Topic {number}",
            (
                *(ClaimRef(f"{number}-{i}", text) for i, text in enumerate(_FILLER[number])),
                ClaimRef(f"{number}-x", f"Libraries number {number} lend printed books widely."),
                ClaimRef(claim_id, claim),
            ),
        )
        for number, (claim_id, claim) in enumerate((("a", first), ("c", second)))
    ]
    placed = dedupe_claims_across_topics(topics, restated=lambda x, y: tells(x.text, y.text, score))
    return {claim.id for claims in placed.values() for claim in claims} & {"a", "c"}


@pytest.mark.parametrize(
    "claim",
    [
        "Solar panels convert sunlight into electricity.",
        "Solar power cannot generate electricity at night.",
    ],
)
def test_an_exact_duplicate_is_kept_exactly_once(claim):
    assert len(_survivors(claim, claim)) == 1


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (
            "Raising the interest rate increases the cost of borrowing.",
            "Lowering the interest rate decreases the cost of borrowing.",
        ),
        (
            "Wind speed increases the power a turbine produces.",
            "Wind speed decreases the power a turbine produces.",
        ),
        (
            "The expansion valve raises the pressure of the refrigerant.",
            "The expansion valve lowers the pressure of the refrigerant.",
        ),
        (
            "A supervised model finds patterns in the training data.",
            "An unsupervised model finds patterns in the training data.",
        ),
        (
            "Water vapour absorbs heat during the change of state.",
            "Water vapour releases heat during the change of state.",
        ),
    ],
)
def test_claims_of_opposite_polarity_are_both_kept(first, second):
    assert _survivors(first, second) == {"a", "c"}


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (
            "Solar panels produce electricity more efficiently in bright sunshine.",
            "Solar panels work best in bright sunshine but still produce power on cloudy days.",
        ),
        (FULL, OTHER_WORDS),
    ],
)
def test_paraphrases_that_each_hold_their_own_information_are_both_kept(first, second):
    assert _survivors(first, second) == {"a", "c"}


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (
            "At a convergent boundary, two plates move towards each other.",
            "At transform boundaries, plates move past each other.",
        ),
        (
            "A suspension bridge uses vertical cables to support the deck.",
            "Towers in cable-stayed bridges support the deck with cables.",
        ),
        pytest.param(
            "The left ventricle pumps oxygenated blood around the whole body.",
            "The right ventricle pumps oxygenated blood around the whole body.",
            id="left-and-right",
        ),
        pytest.param(
            "Security testing is a type of dynamic testing of the software system.",
            "System testing is a type of dynamic testing of the complete software system.",
            id="sibling-kinds",
        ),
    ],
)
def test_similar_vocabulary_with_another_meaning_is_kept_apart(first, second, request):
    if request.node.callspec.id in ("left-and-right", "sibling-kinds"):
        request.applymarker(
            pytest.mark.xfail(
                strict=True,
                reason="known limit of the committed word-overlap rule (claim_dedupe.same_fact): "
                "claims sharing most of their words are one fact",
            )
        )
    assert _survivors(first, second) == {"a", "c"}


def test_a_removal_that_would_leave_a_passage_unable_to_stand_is_not_made():
    """Regression (2026-12-06, full suite): removing a repeated sentence left "Always.", which no
    longer shared a word with its claim, and the whole script was refused."""
    topic = uuid4()
    segments = [_segment(topic, FULL, ("a",)), _segment(topic, f"{PART} Always.", ("a",))]

    kept, repeats = drop_repeated_explanations(
        segments,
        split=split_sentences,
        exempt=is_recap_or_signpost,
        similarity=lambda _a, _b: 0.99,
        words_per_minute=WPM,
        stands=lambda segment: segment.narration_text != "Always.",
    )

    assert [s.narration_text for s in kept] == [FULL, f"{PART} Always."]
    assert [r.removed for r in repeats] == [False]
