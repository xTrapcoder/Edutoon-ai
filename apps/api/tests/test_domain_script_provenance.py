"""``domain/script_provenance.py`` - pure, no fixtures, no DB.

``filter_and_validate`` turns a raw script draft into a validated one:
citations narrowed to the supported set, every fact-bearing segment proven
to keep at least one, durations recomputed from word count.
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from edutoon.domain.script import ScriptDraft, ScriptSegmentDraft
from edutoon.domain.script_provenance import (
    UnsourcedSegmentError,
    ValidatedScriptDraft,
    filter_and_validate,
)

WPM = 150


def _segment(
    narration: str,
    claim_ids: list[str],
    *,
    index: int = 0,
    connective: bool = False,
) -> ScriptSegmentDraft:
    return ScriptSegmentDraft(
        segment_index=index,
        narration_text=narration,
        claim_ids=claim_ids,
        estimated_duration_ms=0,  # deliberately wrong - the domain recomputes
        connective=connective,
    )


def _draft(*segments: ScriptSegmentDraft, title: str = "A script") -> ScriptDraft:
    return ScriptDraft(title=title, segments=list(segments), estimated_duration_ms=0)


def test_validates_a_well_sourced_draft() -> None:
    c1, c2 = uuid4(), uuid4()
    draft = _draft(
        _segment("Plants make food from light.", [str(c1)], index=0),
        _segment("Chlorophyll is the pigment involved.", [str(c2)], index=1),
    )

    result = filter_and_validate(draft, {c1, c2}, WPM)

    assert isinstance(result, ValidatedScriptDraft)
    assert result.title == "A script"
    assert [s.segment_index for s in result.segments] == [0, 1]
    assert result.segments[0].claim_verification_ids == (c1,)
    assert result.segments[1].claim_verification_ids == (c2,)


def test_unsourced_fact_bearing_segment_is_rejected() -> None:
    c1 = uuid4()
    draft = _draft(
        _segment("A well sourced sentence.", [str(c1)], index=0),
        _segment("An unsourced assertion.", [], index=1),
    )

    with pytest.raises(UnsourcedSegmentError) as excinfo:
        filter_and_validate(draft, {c1}, WPM)

    assert excinfo.value.segment_index == 1


def test_segment_left_unsourced_after_filtering_is_rejected() -> None:
    supported, dropped = uuid4(), uuid4()
    draft = _draft(_segment("Rests only on a dropped claim.", [str(dropped)]))

    with pytest.raises(UnsourcedSegmentError):
        filter_and_validate(draft, {supported}, WPM)


def test_connective_segment_may_carry_no_citations() -> None:
    c1 = uuid4()
    draft = _draft(
        _segment("Let us look at how plants feed.", [], index=0, connective=True),
        _segment("They turn light into chemical energy.", [str(c1)], index=1),
    )

    result = filter_and_validate(draft, {c1}, WPM)

    assert result.segments[0].connective is True
    assert result.segments[0].claim_verification_ids == ()


def test_claim_ids_outside_the_supported_set_are_dropped() -> None:
    supported, unsupported = uuid4(), uuid4()
    draft = _draft(_segment("Cites one good, one bad.", [str(supported), str(unsupported)]))

    result = filter_and_validate(draft, {supported}, WPM)

    assert result.segments[0].claim_verification_ids == (supported,)


def test_malformed_claim_id_is_dropped_not_raised() -> None:
    supported = uuid4()
    draft = _draft(_segment("Has a junk id too.", [str(supported), "not-a-uuid"]))

    result = filter_and_validate(draft, {supported}, WPM)

    assert result.segments[0].claim_verification_ids == (supported,)


def test_duplicate_claim_ids_are_deduplicated_in_order() -> None:
    c1, c2 = uuid4(), uuid4()
    draft = _draft(_segment("Repeats a citation.", [str(c1), str(c2), str(c1), str(c2)]))

    result = filter_and_validate(draft, {c1, c2}, WPM)

    assert result.segments[0].claim_verification_ids == (c1, c2)


def test_duration_is_computed_from_word_count() -> None:
    c1 = uuid4()
    narration = " ".join(["word"] * 90)  # 90 words
    draft = _draft(_segment(narration, [str(c1)]))

    result = filter_and_validate(draft, {c1}, 180)

    # 90 words / 180 wpm = 0.5 min = 30_000 ms.
    assert result.segments[0].estimated_duration_ms == 30_000
    assert result.estimated_duration_ms == 30_000


def test_total_duration_is_the_sum_of_segment_estimates() -> None:
    c1, c2 = uuid4(), uuid4()
    draft = _draft(
        _segment(" ".join(["w"] * 60), [str(c1)], index=0),
        _segment(" ".join(["w"] * 30), [str(c2)], index=1),
    )

    result = filter_and_validate(draft, {c1, c2}, 60)

    assert [s.estimated_duration_ms for s in result.segments] == [60_000, 30_000]
    assert result.estimated_duration_ms == 90_000


def test_segment_positions_are_assigned_from_order_not_the_draft() -> None:
    c1, c2 = uuid4(), uuid4()
    draft = _draft(
        _segment("First.", [str(c1)], index=7),
        _segment("Second.", [str(c2)], index=42),
    )

    result = filter_and_validate(draft, {c1, c2}, WPM)

    assert [s.segment_index for s in result.segments] == [0, 1]


def test_non_positive_words_per_minute_is_a_value_error() -> None:
    c1 = uuid4()
    draft = _draft(_segment("Anything.", [str(c1)]))

    with pytest.raises(ValueError):
        filter_and_validate(draft, {c1}, 0)


def test_validated_structure_is_immutable() -> None:
    c1 = uuid4()
    draft = _draft(_segment("Immutable please.", [str(c1)]))

    result = filter_and_validate(draft, {c1}, WPM)

    assert isinstance(result.segments, tuple)
    assert isinstance(result.segments[0].claim_verification_ids, tuple)
    with pytest.raises(AttributeError):
        result.title = "changed"  # type: ignore[misc]


def test_empty_draft_validates_to_an_empty_result() -> None:
    result = filter_and_validate(_draft(), set[UUID](), WPM)

    assert result.segments == ()
    assert result.estimated_duration_ms == 0


# --- names that cannot be invented ------------------------------------------------------------


def _grounded(narration: str, claim_text: str) -> ValidatedScriptDraft:
    from edutoon.domain.script_provenance import GroundingReference

    claim = uuid4()
    return filter_and_validate(
        _draft(_segment(narration, [str(claim)])),
        {claim},
        WPM,
        grounding=GroundingReference(topic_texts={None: claim_text}, frame_text="A lesson"),
        claim_texts={claim: claim_text},
    )


def test_earth_sun_and_moon_are_not_names_a_claim_must_contain() -> None:
    """Regression: a plate-tectonics script failed after two rewrites over the word "Earth" in a
    section whose claims talk about plates. The planet is not a name that could be invented."""
    claim = "Plates are pieces of the lithosphere that move slowly over the mantle."
    result = _grounded("Over millions of years, the plates move across the Earth's surface.", claim)
    assert len(result.segments) == 1
    _grounded("Heat from the Sun and the Moon's pull both move the plates.", claim)


def test_any_other_capitalised_name_must_still_come_from_the_claims() -> None:
    from edutoon.domain.script_provenance import UngroundedSegmentError

    claim = "Plates are pieces of the lithosphere that move slowly over the mantle."
    with pytest.raises(UngroundedSegmentError) as caught:
        _grounded("The plates move, as Alfred Wegener first argued in Germany.", claim)
    named = {token for _, token in caught.value.tokens}
    assert {"Alfred", "Wegener", "Germany"} <= named
    assert "Earth" not in named


# --- a closing is kept without a citation ------------------------------------------------------


def test_a_closing_the_writer_did_not_flag_as_connective_is_kept():
    """Regression: three of four real scripts ended abruptly because the writer's closing ("This
    concludes our lesson ... we've learned about different types of boundaries") came back with no
    claim ids and was not flagged connective, so it was dropped whole."""
    cited = uuid4()
    draft = ScriptDraft(
        title="Plate tectonics",
        segments=[
            _segment("Plates slide past each other at transform boundaries.", [str(cited)]),
            _segment(
                "This concludes our lesson on plate tectonics. We've learned about different "
                "types of boundaries and the effects they have on our planet.",
                [],
                connective=False,
            ),
        ],
        estimated_duration_ms=0,
    )

    result = filter_and_validate(draft, {cited}, WPM)

    assert [s.connective for s in result.segments] == [False, True]
    assert result.segments[1].claim_verification_ids == ()


def test_an_uncited_passage_that_states_a_fact_is_still_rejected():
    draft = ScriptDraft(
        title="Plate tectonics",
        segments=[_segment("Magma rises to form new crust at ridges.", [], connective=False)],
        estimated_duration_ms=0,
    )
    with pytest.raises(UnsourcedSegmentError):
        filter_and_validate(draft, set(), WPM)


# --- merge_to_limit ----------------------------------------------------------------------------


def test_segments_over_the_limit_are_joined_shortest_neighbours_first():
    from edutoon.domain.script import merge_to_limit

    a, b = uuid4(), uuid4()
    segments = [
        _segment("A long first passage with many words in it to keep it apart.", [str(a)], index=0),
        _segment("Short.", [], index=1, connective=True),
        _segment("Tiny.", [str(b)], index=2),
        _segment("Another long passage with just as many words as the first.", [str(a)], index=3),
    ]

    merged = merge_to_limit(segments, 3, WPM)

    assert [s.narration_text for s in merged] == [
        "A long first passage with many words in it to keep it apart.",
        "Short. Tiny.",
        "Another long passage with just as many words as the first.",
    ]
    assert merged[1].claim_ids == [str(b)]
    assert merged[1].connective is False  # one of the two cited a claim
    assert [s.segment_index for s in merged] == [0, 1, 2]
    assert merged[1].estimated_duration_ms == round(2 / WPM * 60_000)


def test_two_connective_passages_stay_connective_when_joined():
    from edutoon.domain.script import merge_to_limit

    merged = merge_to_limit(
        [_segment("Welcome.", [], connective=True), _segment("Let us begin.", [], connective=True)],
        1,
        WPM,
    )

    assert merged[0].connective is True
    assert merged[0].claim_ids == []


def test_segments_within_the_limit_are_left_alone_and_reindexed():
    from edutoon.domain.script import merge_to_limit

    segments = [_segment("One.", [], index=5), _segment("Two.", [], index=9)]

    merged = merge_to_limit(segments, 5, WPM)

    assert [s.narration_text for s in merged] == ["One.", "Two."]
    assert [s.segment_index for s in merged] == [0, 1]


# --- a concept named with another concept's claim ---------------------------------------------


def _grounded_in(narration: str, claim_text: str, frame_text: str) -> ValidatedScriptDraft:
    from edutoon.domain.script_provenance import GroundingReference

    claim = uuid4()
    return filter_and_validate(
        _draft(_segment(narration, [str(claim)])),
        {claim},
        WPM,
        grounding=GroundingReference(topic_texts={None: claim_text}, frame_text=frame_text),
        claim_texts={claim: claim_text},
    )


SYSTEM_TESTING_CLAIM = (
    "System testing is a level of testing where the integrated system is tested as a whole."
)
TESTING_TITLES = "Software Verification, Validation and Testing Software Testing Levels"


def test_integration_testing_presented_with_the_system_testing_claim_is_rejected() -> None:
    """Regression (Software Verification, Validation and Testing, 2026-10-21): the words overlap
    ("testing", "integrated"), so the citation passed every word check and the sentence judge."""
    from edutoon.domain.script_provenance import CONCEPT_TOKEN_KIND, UngroundedSegmentError

    with pytest.raises(UngroundedSegmentError) as caught:
        _grounded_in(
            "Next, we have integration testing. This checks how different modules work together.",
            SYSTEM_TESTING_CLAIM,
            TESTING_TITLES,
        )
    assert caught.value.tokens == ((CONCEPT_TOKEN_KIND, "integration testing"),)
    assert "integration testing" in str(caught.value)


def test_the_system_testing_claim_still_supports_its_own_paraphrase() -> None:
    result = _grounded_in(
        "System testing checks the whole integrated system at once.",
        SYSTEM_TESTING_CLAIM,
        TESTING_TITLES,
    )
    assert len(result.segments) == 1


def test_the_concept_check_needs_the_lessons_titles() -> None:
    # Without a grounding reference (the deck engine's own path) only the citation rules apply.
    claim = uuid4()
    result = filter_and_validate(
        _draft(_segment("Next, we have integration testing.", [str(claim)])),
        {claim},
        WPM,
        claim_texts={claim: SYSTEM_TESTING_CLAIM},
    )
    assert len(result.segments) == 1
