"""``domain.script_duration`` - pure duration allocation/splitting maths (Phase 7).

No I/O, no provider, no database: every case here is deterministic arithmetic.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from edutoon.domain.script_duration import (
    allocate_topic_budgets,
    effective_section_floor,
    max_provider_calls,
    split_topic_budget,
)

# --- effective_section_floor -------------------------------------------------------
# The owner's "dynamic topic count" rule (2026-10-27): standard depth when the target has
# time for it, concise coverage when it does not, refusal only when even the absolute
# floor cannot fit.


def test_floor_stays_standard_when_every_topic_fits_at_the_standard_floor() -> None:
    # 10 topics x 30 s = 300 s <= 600 s target -> standard floor, not concise.
    result = effective_section_floor(
        topic_count=10,
        target_duration_ms=600_000,
        standard_floor_ms=30_000,
        absolute_floor_ms=10_000,
    )
    assert result.floor_ms == 30_000
    assert result.concise is False


def test_floor_drops_to_largest_below_standard_when_topics_exceed_standard_fit() -> None:
    # 25 topics x 30 s = 750 s > 600 s target. 600 // 25 = 24 s, still above the 10 s
    # absolute floor, so coverage is concise at 24 s per section.
    result = effective_section_floor(
        topic_count=25,
        target_duration_ms=600_000,
        standard_floor_ms=30_000,
        absolute_floor_ms=10_000,
    )
    assert result.floor_ms == 24_000
    assert result.concise is True


def test_floor_at_the_absolute_edge_is_still_accepted_as_concise() -> None:
    # 60 topics x 10 s = exactly 600 s target -> accepted at the absolute floor.
    result = effective_section_floor(
        topic_count=60,
        target_duration_ms=600_000,
        standard_floor_ms=30_000,
        absolute_floor_ms=10_000,
    )
    assert result.floor_ms == 10_000
    assert result.concise is True


def test_floor_between_standard_and_absolute_is_target_divided_by_topic_count() -> None:
    # 59 topics against 600 s: 600_000 // 59 = 10_169 ms per section. Concise, and still
    # above the 10 s absolute floor (just).
    result = effective_section_floor(
        topic_count=59,
        target_duration_ms=600_000,
        standard_floor_ms=30_000,
        absolute_floor_ms=10_000,
    )
    assert result.floor_ms == 10_169
    assert result.concise is True


def test_refuses_when_even_the_absolute_floor_cannot_fit() -> None:
    # 61 topics x 10 s = 610 s > 600 s target -> cannot fit even the absolute floor.
    with pytest.raises(ValueError, match="absolute floor"):
        effective_section_floor(
            topic_count=61,
            target_duration_ms=600_000,
            standard_floor_ms=30_000,
            absolute_floor_ms=10_000,
        )


def test_refuses_a_configuration_bug_with_absolute_above_standard() -> None:
    with pytest.raises(ValueError, match="standard_floor_ms must be >="):
        effective_section_floor(
            topic_count=1,
            target_duration_ms=600_000,
            standard_floor_ms=10_000,
            absolute_floor_ms=30_000,
        )


def test_refuses_zero_topics() -> None:
    with pytest.raises(ValueError, match="topic_count"):
        effective_section_floor(
            topic_count=0,
            target_duration_ms=600_000,
            standard_floor_ms=30_000,
            absolute_floor_ms=10_000,
        )


# --- allocate_topic_budgets --------------------------------------------------------


def test_single_topic_gets_the_whole_target() -> None:
    topic = uuid4()
    (budget,) = allocate_topic_budgets(
        topic_ids=[topic],
        claim_counts={topic: 3},
        target_duration_ms=300_000,
        min_section_duration_ms=30_000,
    )
    assert budget.topic_id == topic
    assert budget.duration_ms == 300_000


def test_equal_evidence_splits_the_remainder_equally() -> None:
    topics = [uuid4(), uuid4(), uuid4()]
    budgets = allocate_topic_budgets(
        topic_ids=topics,
        claim_counts={t: 2 for t in topics},
        target_duration_ms=300_000,
        min_section_duration_ms=30_000,
    )
    # floor 30_000 each (90_000 total), remainder 210_000 split evenly -> 100_000 each
    assert [b.duration_ms for b in budgets] == [100_000, 100_000, 100_000]


def test_more_evidence_gets_a_larger_share() -> None:
    heavy, light = uuid4(), uuid4()
    budgets = allocate_topic_budgets(
        topic_ids=[heavy, light],
        claim_counts={heavy: 3, light: 1},
        target_duration_ms=100_000,
        min_section_duration_ms=10_000,
    )
    by_id = {b.topic_id: b.duration_ms for b in budgets}
    assert by_id[heavy] > by_id[light]


def test_allocation_always_sums_exactly_to_the_target() -> None:
    # An odd target that does not divide evenly across topics, to exercise the
    # leftover-distribution loop.
    topics = [uuid4() for _ in range(7)]
    budgets = allocate_topic_budgets(
        topic_ids=topics,
        claim_counts={t: i + 1 for i, t in enumerate(topics)},
        target_duration_ms=1_000_003,
        min_section_duration_ms=30_000,
    )
    assert sum(b.duration_ms for b in budgets) == 1_000_003


def test_a_topic_missing_from_claim_counts_still_gets_a_fair_share() -> None:
    known, unknown = uuid4(), uuid4()
    budgets = allocate_topic_budgets(
        topic_ids=[known, unknown],
        claim_counts={known: 5},  # unknown has no entry at all
        target_duration_ms=200_000,
        min_section_duration_ms=10_000,
    )
    by_id = {b.topic_id: b.duration_ms for b in budgets}
    # unknown is treated as weight 1, known as weight 5: not starved to the floor.
    assert by_id[unknown] > 10_000


def test_too_many_topics_for_the_target_raises() -> None:
    topics = [uuid4() for _ in range(5)]
    with pytest.raises(ValueError, match="cannot each receive"):
        allocate_topic_budgets(
            topic_ids=topics,
            claim_counts={t: 1 for t in topics},
            target_duration_ms=100_000,
            min_section_duration_ms=30_000,
        )


def test_empty_topic_list_raises() -> None:
    with pytest.raises(ValueError, match="at least one topic"):
        allocate_topic_budgets(
            topic_ids=[],
            claim_counts={},
            target_duration_ms=100_000,
            min_section_duration_ms=30_000,
        )


def test_non_positive_floor_raises() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        allocate_topic_budgets(
            topic_ids=[uuid4()],
            claim_counts={},
            target_duration_ms=100_000,
            min_section_duration_ms=0,
        )


def test_allocation_is_deterministic() -> None:
    topics = [uuid4() for _ in range(4)]
    counts = {t: i + 1 for i, t in enumerate(topics)}
    first = allocate_topic_budgets(
        topic_ids=topics,
        claim_counts=counts,
        target_duration_ms=777_777,
        min_section_duration_ms=30_000,
    )
    second = allocate_topic_budgets(
        topic_ids=topics,
        claim_counts=counts,
        target_duration_ms=777_777,
        min_section_duration_ms=30_000,
    )
    assert first == second


# --- split_topic_budget -------------------------------------------------------------


def test_a_budget_within_the_cap_is_not_split() -> None:
    assert split_topic_budget(250_000, max_section_duration_ms=300_000) == (250_000,)


def test_a_budget_at_exactly_the_cap_is_not_split() -> None:
    assert split_topic_budget(300_000, max_section_duration_ms=300_000) == (300_000,)


def test_an_over_cap_budget_splits_into_even_chunks() -> None:
    chunks = split_topic_budget(700_000, max_section_duration_ms=300_000)
    assert len(chunks) == 3
    assert sum(chunks) == 700_000
    assert max(chunks) - min(chunks) <= 1


def test_a_very_long_budget_splits_into_many_bounded_chunks() -> None:
    chunks = split_topic_budget(3_600_000, max_section_duration_ms=300_000)
    assert len(chunks) == 12
    assert sum(chunks) == 3_600_000
    assert all(chunk <= 300_000 for chunk in chunks)


@pytest.mark.parametrize(
    "duration_ms,max_section_duration_ms", [(0, 100), (-1, 100), (100, 0), (100, -1)]
)
def test_non_positive_arguments_raise(duration_ms: int, max_section_duration_ms: int) -> None:
    with pytest.raises(ValueError):
        split_topic_budget(duration_ms, max_section_duration_ms=max_section_duration_ms)


# --- max_provider_calls --------------------------------------------------------------


def test_max_provider_calls_matches_the_defaults() -> None:
    # D/M + n = 3_600_000/300_000 + 20 = 12 + 20 = 32 sections; 1 outline + 2*32.
    assert (
        max_provider_calls(
            max_target_duration_ms=3_600_000,
            max_section_duration_ms=300_000,
            max_script_sections=20,
        )
        == 65
    )


def test_max_provider_calls_is_an_upper_bound_on_a_real_allocation() -> None:
    max_target = 3_600_000
    max_section = 300_000
    max_sections = 20
    budget = max_provider_calls(
        max_target_duration_ms=max_target,
        max_section_duration_ms=max_section,
        max_script_sections=max_sections,
    )

    # A pathological real allocation: as many topics as allowed, each getting
    # just over a multiple of the per-call cap so every one needs an extra chunk.
    topics = [uuid4() for _ in range(max_sections)]
    budgets = allocate_topic_budgets(
        topic_ids=topics,
        claim_counts={t: 1 for t in topics},
        target_duration_ms=max_target,
        min_section_duration_ms=30_000,
    )
    total_calls = sum(
        len(split_topic_budget(b.duration_ms, max_section_duration_ms=max_section)) for b in budgets
    )
    # 1 outline + total_calls (first pass) + total_calls (bounded correction pass)
    assert 1 + 2 * total_calls <= budget


# --- decide_length_correction ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("estimated", "limited", "expected"),
    [
        (290_000, False, "within_tolerance"),
        (290_000, True, "within_tolerance"),
        (345_000, False, "within_tolerance"),
        (150_000, False, "rescale"),
        (150_000, True, "skip_evidence_limited"),
        (400_000, False, "rescale"),
        (400_000, True, "rescale"),  # too long never needs new facts, so it is always corrected
    ],
)
def test_decide_length_correction(estimated, limited, expected):
    from edutoon.domain.script_duration import decide_length_correction

    assert decide_length_correction(estimated, 300_000, 0.15, evidence_limited=limited) == expected


def test_a_topic_can_be_given_a_larger_floor_of_its_own():
    """A section shared by two topics needs the topic floor for each (2026-10-29)."""
    shared, single = uuid4(), uuid4()
    budgets = allocate_topic_budgets(
        topic_ids=[shared, single],
        claim_counts={shared: 1, single: 9},
        target_duration_ms=25_000,
        min_section_duration_ms=10_000,
        min_durations_ms={shared: 11_500},
    )
    assert [b.duration_ms for b in budgets][0] >= 11_500
    assert [b.duration_ms for b in budgets][1] >= 10_000
    assert sum(b.duration_ms for b in budgets) == 25_000
