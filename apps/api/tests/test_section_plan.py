"""Which accepted topics share a script section (``domain.section_plan``) - pure rules."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from edutoon.domain.section_plan import group_sizes, plan_sections, round_robin_claims


def _ids(count: int) -> list[UUID]:
    return [uuid4() for _ in range(count)]


def _plan(count: int, *, target_ms: int = 600_000, max_sections: int = 60):
    ids = _ids(count)
    return ids, plan_sections(
        ids,
        claim_counts={topic_id: 3 for topic_id in ids},
        target_duration_ms=target_ms,
        standard_floor_ms=30_000,
        absolute_floor_ms=10_000,
        max_sections=max_sections,
    )


@pytest.mark.parametrize(
    ("count", "sections", "concise", "grouped"),
    [
        (10, 10, False, False),  # standard depth
        (20, 20, False, False),  # 20 x 30 s = exactly 10 min
        (25, 25, True, False),  # concise: one section each, under 30 s
        (40, 40, True, False),
        (60, 60, True, False),  # 60 x 10 s = exactly 10 min
        (61, 60, True, True),  # beyond: shared sections
        (150, 60, True, True),
        (400, 60, True, True),
    ],
)
def test_every_topic_count_is_planned_and_none_is_dropped(count, sections, concise, grouped):
    ids, plan = _plan(count)

    assert len(plan.sections) == sections
    assert (plan.concise, plan.grouped) == (concise, grouped)
    covered = [topic_id for section in plan.sections for topic_id in section.topic_ids]
    assert covered == ids  # every topic, once, in reading order
    assert sum(section.duration_ms for section in plan.sections) == 600_000
    assert all(section.duration_ms >= 10_000 for section in plan.sections)


def test_groups_are_contiguous_and_as_even_as_possible():
    assert group_sizes(61, 60) == [2] + [1] * 59
    assert group_sizes(150, 60) == [3] * 30 + [2] * 30


def test_the_section_ceiling_groups_even_when_the_target_has_room():
    _, plan = _plan(8, max_sections=3)
    assert [len(section.topic_ids) for section in plan.sections] == [3, 3, 2]
    assert plan.grouped


def test_a_target_shorter_than_one_section_is_a_caller_error():
    with pytest.raises(ValueError, match="shorter than one section"):
        _plan(3, target_ms=5_000)


def test_round_robin_gives_every_topic_a_claim_before_any_topic_a_second():
    claims = [["a1", "a2", "a3"], ["b1"], ["c1", "c2"]]
    assert round_robin_claims(claims, 3) == ["a1", "b1", "c1"]
    assert round_robin_claims(claims, 5) == ["a1", "b1", "c1", "a2", "c2"]
    assert round_robin_claims(claims, 99) == ["a1", "b1", "c1", "a2", "c2", "a3"]


# --- a shared section gives every topic in it the topic floor (2026-10-29) -----------------------
#
# Regression: a 15-topic, 2-minute heart lesson was planned as 12 sections of exactly 10 s, so each
# of its three two-topic sections gave its topics 5 s - and the writer's 8.4 s for the first left
# "The Human Heart" with 3.2 s and "Heart Chambers" with 4.5 s.

TOPIC_FLOOR = 5_750


def _heart(topic_floor_ms: int):
    ids = _ids(15)
    return ids, plan_sections(
        ids,
        claim_counts={topic_id: 2 for topic_id in ids},
        target_duration_ms=120_000,
        standard_floor_ms=30_000,
        absolute_floor_ms=10_000,
        max_sections=60,
        topic_floor_ms=topic_floor_ms,
    )


def test_without_a_topic_floor_a_shared_section_gives_each_topic_only_half_of_ten_seconds():
    _, plan = _heart(0)
    assert len(plan.sections) == 12
    shared = [s for s in plan.sections if len(s.topic_ids) == 2]
    assert shared and all(s.duration_ms // 2 < TOPIC_FLOOR for s in shared)


def test_with_a_topic_floor_every_topic_of_a_shared_section_has_its_floor():
    ids, plan = _heart(TOPIC_FLOOR)

    assert len(plan.sections) == 11  # 4 shared x 11.5 s + 7 single x 10 s = 116 s <= 120 s
    assert plan.topic_floor_met is True
    assert sum(s.duration_ms for s in plan.sections) == 120_000
    for section in plan.sections:
        assert section.duration_ms >= max(10_000, len(section.topic_ids) * TOPIC_FLOOR)
    assert [t for s in plan.sections for t in s.topic_ids] == ids  # none dropped, order kept


def test_when_even_the_topic_floor_cannot_fit_the_plan_is_unchanged_and_says_so():
    ids = _ids(400)
    common = dict(
        claim_counts={topic_id: 3 for topic_id in ids},
        target_duration_ms=600_000,
        standard_floor_ms=30_000,
        absolute_floor_ms=10_000,
        max_sections=60,
    )
    plain = plan_sections(ids, **common)  # type: ignore[arg-type]
    floored = plan_sections(ids, **common, topic_floor_ms=TOPIC_FLOOR)  # type: ignore[arg-type]

    assert floored.topic_floor_met is False  # 400 x 5.75 s is far more than 600 s
    assert [s.topic_ids for s in floored.sections] == [s.topic_ids for s in plain.sections]
    assert [s.duration_ms for s in floored.sections] == [s.duration_ms for s in plain.sections]


def test_a_plan_with_one_section_per_topic_is_unchanged_by_the_topic_floor():
    ids = _ids(10)
    common = dict(
        claim_counts={topic_id: 3 for topic_id in ids},
        target_duration_ms=300_000,
        standard_floor_ms=30_000,
        absolute_floor_ms=10_000,
        max_sections=60,
    )
    plain = plan_sections(ids, **common)  # type: ignore[arg-type]
    floored = plan_sections(ids, **common, topic_floor_ms=TOPIC_FLOOR)  # type: ignore[arg-type]
    assert [s.topic_ids for s in floored.sections] == [s.topic_ids for s in plain.sections]
    assert [s.duration_ms for s in floored.sections] == [s.duration_ms for s in plain.sections]
    assert floored.topic_floor_met is True
