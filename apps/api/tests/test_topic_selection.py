"""Which accepted topics a lesson explains when not all fit (``domain.topic_selection``).

Owner's rule (2026-10-29): every topic in a lesson gets a real explanation within the chosen
length; the rest are omitted and reported. Regression: a 2-minute lesson of 15 topics gave most of
them 5-9 s.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from edutoon.domain.topic_selection import (
    TopicCandidate,
    capacity,
    select_topics,
    selection_budget_ms,
)

MIN = 23_000
OVERHEAD = 10_000


def _topics(claims: list[int], user: set[int] | None = None) -> list[TopicCandidate]:
    return [
        TopicCandidate(
            topic_id=uuid4(), title=f"T{i}", user_typed=i in (user or set()), claim_count=n
        )
        for i, n in enumerate(claims)
    ]


def test_a_two_minute_lesson_explains_four_topics_properly():
    assert capacity(120_000, min_topic_ms=MIN, overhead_ms=OVERHEAD) == 4
    assert capacity(600_000, min_topic_ms=MIN, overhead_ms=OVERHEAD) == 25


def test_every_topic_is_kept_when_all_fit():
    topics = _topics([2, 3, 4])
    selection = select_topics(
        topics, target_ms=120_000, min_topic_ms=MIN, overhead_ms=OVERHEAD, max_topics=60
    )
    assert selection.selected == tuple(t.topic_id for t in topics)
    assert selection.omitted == ()


def test_the_best_evidenced_topics_are_kept_and_the_rest_reported_in_reading_order():
    topics = _topics([2, 6, 1, 5, 3, 4, 2])
    selection = select_topics(
        topics, target_ms=120_000, min_topic_ms=MIN, overhead_ms=OVERHEAD, max_topics=60
    )
    kept = [t.title for t in topics if t.topic_id in selection.selected]
    left = [t.title for t in topics if t.topic_id in selection.omitted]
    assert kept == ["T1", "T3", "T4", "T5"]  # 6, 5, 3, 4 claims - in reading order
    assert left == ["T0", "T2", "T6"]
    assert selection.needed_for_all_ms == OVERHEAD + 7 * MIN


def test_the_users_own_keyword_topics_are_kept_first():
    topics = _topics([1, 6, 6, 6, 6, 1], user={0, 5})
    selection = select_topics(
        topics, target_ms=120_000, min_topic_ms=MIN, overhead_ms=OVERHEAD, max_topics=60
    )
    assert topics[0].topic_id in selection.selected
    assert topics[5].topic_id in selection.selected
    assert len(selection.selected) == 4


def test_at_least_one_topic_is_always_explained():
    selection = select_topics(
        _topics([3, 3]), target_ms=20_000, min_topic_ms=MIN, overhead_ms=OVERHEAD, max_topics=60
    )
    assert len(selection.selected) == 1


def test_no_topics_is_an_error():
    with pytest.raises(ValueError):
        select_topics([], target_ms=60_000, min_topic_ms=MIN, overhead_ms=OVERHEAD, max_topics=60)


def test_main_sections_come_before_their_subtopics():
    """Regression (2026-10-29, fresh "Budgeting basics" PDF, 120 s): ranked by evidence alone, the
    lesson kept two subtopics of kept sections and left out the section "Types of Expenses"."""
    titles = [
        ("Budgeting Basics", 0, 7),
        ("Types of Expenses", 1, 5),
        ("50/30/20 Guideline", 1, 8),
        ("Emergency Fund", 1, 6),
        ("Needs vs Wants", 2, 7),
        ("Building an Emergency Fund", 2, 6),
    ]
    topics = [
        TopicCandidate(topic_id=uuid4(), title=t, user_typed=False, claim_count=n, depth=d)
        for t, d, n in titles
    ]
    selection = select_topics(
        topics, target_ms=120_000, min_topic_ms=MIN, overhead_ms=OVERHEAD, max_topics=60
    )
    kept = [t.title for t in topics if t.topic_id in selection.selected]
    assert kept == ["Budgeting Basics", "Types of Expenses", "50/30/20 Guideline", "Emergency Fund"]


def test_a_topic_with_one_claim_comes_after_those_that_can_be_explained():
    topics = [
        TopicCandidate(topic_id=uuid4(), title=f"T{i}", user_typed=False, claim_count=n, depth=0)
        for i, n in enumerate([1, 3, 3, 3, 3])
    ]
    selection = select_topics(
        topics, target_ms=120_000, min_topic_ms=MIN, overhead_ms=OVERHEAD, max_topics=60
    )
    assert selection.omitted == (topics[0].topic_id,)


def test_the_ceiling_bounds_the_topics_at_the_cautious_pace():
    # Regression, 2026-10-30: a 46-page technical report at 10:00 kept 25 topics by the target
    # alone; its narration ran slower than its words, and the ceiling trim left 14 of them 7-20 s.
    topics = _topics([3] * 40)
    by_target = select_topics(
        topics, target_ms=600_000, min_topic_ms=MIN, overhead_ms=OVERHEAD, max_topics=60
    )
    assert by_target.capacity == 25
    bounded = select_topics(
        topics,
        target_ms=600_000,
        min_topic_ms=MIN,
        overhead_ms=OVERHEAD,
        max_topics=60,
        ceiling_ms=570_000,
        pace_percent=133,
    )
    # (570 - 13.3) s / 30.59 s per topic: each kept topic has its 23 s at the cautious pace.
    assert bounded.capacity == 18
    assert len(bounded.selected) == 18 and len(bounded.omitted) == 22


def test_a_short_target_is_not_changed_by_the_ceiling():
    topics = _topics([3] * 10)
    selection = select_topics(
        topics,
        target_ms=180_000,
        min_topic_ms=MIN,
        overhead_ms=OVERHEAD,
        max_topics=60,
        ceiling_ms=570_000,
        pace_percent=110,
    )
    assert selection.capacity == 7


def test_a_pace_below_the_words_own_is_refused():
    with pytest.raises(ValueError):
        select_topics(
            _topics([3]),
            target_ms=180_000,
            min_topic_ms=MIN,
            overhead_ms=OVERHEAD,
            max_topics=60,
            pace_percent=99,
        )


# --- topics whose evidence is shorter than the minimum (2026-10-30) --------------------------


def _evidenced(title: str, claims: int, evidence_ms: int, depth: int = 0) -> TopicCandidate:
    return TopicCandidate(
        topic_id=uuid4(),
        title=title,
        user_typed=False,
        claim_count=claims,
        depth=depth,
        evidence_ms=evidence_ms,
    )


def test_a_topic_is_not_given_time_its_evidence_cannot_fill():
    """Regression (2026-10-30): a 423-word mutual-funds source at 180 s kept 7 of 10 topics by
    reserving 23 s each, omitted 3 "to fit the length", and came out at 103.6 s. Each topic's
    claims take about 10-15 s to say, so all ten fit."""
    topics = [_evidenced(f"Topic {n}", 3, 14_000) for n in range(10)]
    selection = select_topics(
        topics, target_ms=180_000, min_topic_ms=23_000, overhead_ms=8_000, max_topics=60
    )
    assert selection.omitted == ()
    assert selection.selected == tuple(t.topic_id for t in topics)
    assert selection.needed_for_all_ms == 8_000 + 10 * 14_000


def test_well_evidenced_topics_still_cost_the_full_minimum():
    topics = [_evidenced(f"Topic {n}", 8, 60_000) for n in range(10)]
    by_evidence = select_topics(
        topics, target_ms=120_000, min_topic_ms=23_000, overhead_ms=8_000, max_topics=60
    )
    unknown = select_topics(
        [TopicCandidate(t.topic_id, t.title, False, 8) for t in topics],
        target_ms=120_000,
        min_topic_ms=23_000,
        overhead_ms=8_000,
        max_topics=60,
    )
    assert by_evidence.selected == unknown.selected and len(by_evidence.selected) == 4


def test_a_cheaper_later_topic_fills_time_a_dearer_one_cannot():
    """Preference decides the order; a topic that does not fit does not stop a cheaper one."""
    big = [_evidenced(f"Main {n}", 6, 40_000) for n in range(4)]
    small = _evidenced("Short", 2, 9_000, depth=1)
    selection = select_topics(
        [*big, small], target_ms=110_000, min_topic_ms=23_000, overhead_ms=8_000, max_topics=60
    )
    # 102 s of room: four mains at 23 s (92 s) leave 10 s - enough for the 9 s topic.
    assert set(selection.selected) == {t.topic_id for t in [*big, small]}


def test_the_ceiling_is_kept_at_the_cautious_pace_with_evidence_too():
    topics = [_evidenced(f"Topic {n}", 5, 23_000) for n in range(30)]
    selection = select_topics(
        topics,
        target_ms=600_000,
        min_topic_ms=23_000,
        overhead_ms=8_000,
        max_topics=60,
        ceiling_ms=570_000,
        pace_percent=133,
    )
    cautious = -(-23_000 * 133 // 100)
    assert len(selection.selected) == (570_000 - -(-8_000 * 133 // 100)) // cautious


def test_selection_budget_adds_the_fitting_tolerance():
    assert selection_budget_ms(180_000, 0.15) == 207_000
    assert selection_budget_ms(180_000, 0) == 180_000
    with pytest.raises(ValueError):
        selection_budget_ms(180_000, -0.1)


def _diversification_case() -> list[TopicCandidate]:
    """Nine topics whose evidence plus the 10 s overhead is 181.8 s (the 2026-10-31 PDF + keywords
    run); "Diversification" has the fewest claims, so it is the last one preferred."""
    topics = [_evidenced(f"Topic {n}", 4, 19_088) for n in range(8)]
    topics.append(_evidenced("Diversification", 2, 19_096))
    assert 10_000 + sum(t.evidence_ms or 0 for t in topics) == 181_800
    return topics


def test_diversification_is_omitted_against_the_bare_target():
    """Documents the old behaviour: 181.8 s of need does not fit 180 s."""
    topics = _diversification_case()
    selection = select_topics(
        topics, target_ms=180_000, min_topic_ms=23_000, overhead_ms=10_000, max_topics=60
    )
    assert topics[-1].topic_id in selection.omitted


def test_diversification_is_kept_against_the_budget_fitting_accepts():
    """Regression (2026-10-31): selection and fitting must share one budget. 181.8 s is within the
    207 s (180 s plus 15 %) that fitting accepts, so the topic must not be discarded for exceeding
    the bare target alone."""
    topics = _diversification_case()
    selection = select_topics(
        topics,
        target_ms=selection_budget_ms(180_000, 0.15),
        min_topic_ms=23_000,
        overhead_ms=10_000,
        max_topics=60,
    )
    assert selection.omitted == ()
    assert selection.selected == tuple(t.topic_id for t in topics)


def test_the_tolerance_never_lifts_a_lesson_past_the_ceiling():
    """At the 600 s cap the budget (690 s) is larger than the cap, but the ceiling still bounds."""
    topics = [_evidenced(f"Topic {n}", 5, 23_000) for n in range(40)]
    selection = select_topics(
        topics,
        target_ms=selection_budget_ms(600_000, 0.15),
        min_topic_ms=23_000,
        overhead_ms=8_000,
        max_topics=60,
        ceiling_ms=570_000,
        pace_percent=100,
    )
    assert 8_000 + 23_000 * len(selection.selected) <= 570_000
    assert len(selection.omitted) > 0


def test_the_tolerance_does_not_add_topics_that_were_already_all_kept():
    topics = [_evidenced(f"Topic {n}", 3, 14_000) for n in range(10)]
    plain = select_topics(
        topics, target_ms=180_000, min_topic_ms=23_000, overhead_ms=8_000, max_topics=60
    )
    budgeted = select_topics(
        topics,
        target_ms=selection_budget_ms(180_000, 0.15),
        min_topic_ms=23_000,
        overhead_ms=8_000,
        max_topics=60,
    )
    assert plain.selected == budgeted.selected
