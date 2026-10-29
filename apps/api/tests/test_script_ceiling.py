"""A script is never longer than the longest video that can be made (``domain.script_ceiling``)."""

from __future__ import annotations

import pytest

from edutoon.domain.script_ceiling import PassageCost, trim_to_ceiling
from edutoon.services import scripts as scripts_service
from tests.test_services_scripts import _mock_llm, _project_with_topics, _segment

pytestmark = pytest.mark.provider_mocked


def _p(
    section: str,
    ms: int,
    *explains: str,
    removable: bool = True,
    defines: tuple[str, ...] = (),
) -> PassageCost:
    return PassageCost(
        section=section,
        duration_ms=ms,
        explains=frozenset(explains),
        removable=removable,
        defines=frozenset(defines),
    )


def test_a_script_within_the_ceiling_is_left_alone():
    trim = trim_to_ceiling([_p("a", 100, "A"), _p("b", 100, "B")], 300)
    assert trim.removed == () and trim.within_ceiling and trim.total_ms == 200


def test_the_cut_comes_from_the_longest_section_last_passage_first():
    passages = [
        _p("a", 100, "A"),
        _p("a", 100, "A"),
        _p("a", 100, "A"),
        _p("b", 100, "B"),
        _p("b", 100, "B"),
        _p("closing", 20),
    ]
    trim = trim_to_ceiling(passages, 400)
    assert trim.removed == (2, 4)  # a's last, then b's last (both sections now 200)
    assert trim.within_ceiling and trim.total_ms == 320


def test_no_topic_loses_its_last_explanation_and_the_closing_and_notice_stay():
    passages = [
        _p("intro", 50, removable=False),  # the general-knowledge notice
        _p("a", 300, "A"),
        _p("b", 300, "B"),
        _p("closing", 20),
    ]
    trim = trim_to_ceiling(passages, 100)
    assert trim.removed == ()
    assert not trim.within_ceiling  # reported, never solved by dropping a topic


def test_a_passage_explaining_two_topics_goes_only_if_both_are_explained_elsewhere():
    passages = [_p("a", 200, "A", "B"), _p("a", 100, "A"), _p("b", 100, "B"), _p("end", 10)]
    trim = trim_to_ceiling(passages, 250)
    assert 0 not in trim.removed or {1, 2} <= set(trim.kept)


async def test_a_script_far_over_a_ten_minute_target_is_trimmed_under_the_ceiling(
    db_session, monkeypatch
):
    """The stand-in writer answers every section with three long passages - far more than ten
    minutes in all. The script is cut, by whole passages, to the ceiling less its headroom; every
    topic keeps an explanation."""
    specs = [(f"Topic {n}", [f"Fact {n} is stated here.", f"Another fact {n}."]) for n in range(4)]
    owner, project, topics, claims_by_topic = await _project_with_topics(
        db_session, specs, target_duration_ms=600_000
    )
    long_text = " ".join(["word"] * 130)  # about a minute each at 135 words a minute
    sections = {
        topic.id: [
            [
                _segment(
                    f"Fact {n} is stated here. {long_text}", [str(claims_by_topic[topic.id][0].id)]
                ),
                _segment(f"Another fact {n}. {long_text}", [str(claims_by_topic[topic.id][1].id)]),
                _segment(
                    f"Fact {n} is stated here again. {long_text}",
                    [str(claims_by_topic[topic.id][0].id)],
                ),
            ]
        ]
        for n, topic in enumerate(topics)
    }
    monkeypatch.setenv("MAX_SCRIPT_CORRECTION_ATTEMPTS", "0")
    monkeypatch.setenv("SCRIPT_SUPPORT_CHECK_ENABLED", "false")
    from edutoon.core.config import get_settings

    get_settings.cache_clear()
    try:
        enq = await scripts_service.enqueue_script_generation(
            db_session, project_id=project.id, owner_id=owner.id, idempotency_key="ceiling"
        )
        llm, _, _ = _mock_llm(monkeypatch, sections_by_topic=sections)
        job = await scripts_service.run_generate_script_job(db_session, llm, job_id=enq.job.id)
    finally:
        get_settings.cache_clear()

    assert job.status == "succeeded", job.error
    assert job.result["first_pass_estimated_ms"] > 600_000
    assert job.result["estimated_duration_ms"] <= job.result["ceiling_ms"] == 570_000
    assert job.result["within_ceiling"] is True
    assert job.result["ceiling_trims"]
    from edutoon.repositories import scripts as scripts_repo

    segments = await scripts_repo.list_segments(
        db_session, project_id=project.id, script_id=enq.script.id
    )
    assert {s.topic_id for s in segments} >= {topic.id for topic in topics}


def test_a_topics_only_definition_is_never_cut():
    # The latest passage of the longest section would go first, but it is A's only definition.
    passages = [
        _p("a", 100, "A"),
        _p("a", 100, "A"),
        _p("a", 100, "A", defines=("A",)),
        _p("end", 10),
    ]
    trim = trim_to_ceiling(passages, 150)
    assert 2 in trim.kept
    assert trim.removed == (1, 0) or set(trim.removed) <= {0, 1}


# --- fitting a script to its target ---------------------------------------------------------------


async def _generate(db_session, monkeypatch, specs, sections_for, target_ms):
    owner, project, topics, claims_by_topic = await _project_with_topics(
        db_session, specs, target_duration_ms=target_ms
    )
    monkeypatch.setenv("MAX_SCRIPT_CORRECTION_ATTEMPTS", "0")
    monkeypatch.setenv("SCRIPT_SUPPORT_CHECK_ENABLED", "false")
    from edutoon.core.config import get_settings

    get_settings.cache_clear()
    try:
        enq = await scripts_service.enqueue_script_generation(
            db_session, project_id=project.id, owner_id=owner.id, idempotency_key="fit"
        )
        llm, _, _ = _mock_llm(monkeypatch, sections_by_topic=sections_for(topics, claims_by_topic))
        job = await scripts_service.run_generate_script_job(db_session, llm, job_id=enq.job.id)
    finally:
        get_settings.cache_clear()
    from edutoon.repositories import scripts as scripts_repo

    segments = await scripts_repo.list_segments(
        db_session, project_id=project.id, script_id=enq.script.id
    )
    return job, topics, segments


async def test_a_script_well_over_a_two_minute_target_is_fitted_to_it(db_session, monkeypatch):
    """Regression (2026-10-28): 2-minute lessons came out at 151 s and 172 s - the writer wrote
    more than asked and nothing brought it back. Now whole passages are left out until the script
    fits; every topic keeps its explanation and its definition."""
    specs = [
        (f"Topic {n}", [f"Topic {n} is a kind of thing.", f"Topic {n} fact two is here."])
        for n in range(3)
    ]
    filler = " ".join(["word"] * 60)  # about 27 s a passage at 135 words a minute

    def sections_for(topics, claims_by_topic):
        return {
            topic.id: [
                [
                    _segment(
                        f"Topic {n} is a kind of thing. {filler}",
                        [str(claims_by_topic[topic.id][0].id)],
                    ),
                    _segment(
                        f"Topic {n} fact two is here. {filler}",
                        [str(claims_by_topic[topic.id][1].id)],
                    ),
                    _segment(
                        f"Topic {n} fact two is here again. {filler}",
                        [str(claims_by_topic[topic.id][1].id)],
                    ),
                ]
            ]
            for n, topic in enumerate(topics)
        }

    job, topics, segments = await _generate(db_session, monkeypatch, specs, sections_for, 120_000)

    assert job.status == "succeeded", job.error
    fit = job.result["target_fit"]
    assert fit["topic_floor_ms"] == 5_750
    assert fit["floor_relaxed"] is False
    assert fit["before_ms"] > 200_000
    assert fit["after_ms"] <= 120_000
    assert fit["within_tolerance"] is True
    assert fit["removed"]
    assert job.result["estimated_duration_ms"] <= 120_000
    # Every topic still explained, and by its definition (its first claim).
    for n, topic in enumerate(topics):
        texts = [s.narration_text for s in segments if s.topic_id == topic.id]
        assert any(t.startswith(f"Topic {n} is a kind of thing.") for t in texts)


async def test_a_target_that_cannot_be_met_without_dropping_a_topic_is_reported(
    db_session, monkeypatch
):
    specs = [(f"Topic {n}", [f"Topic {n} fact is here."]) for n in range(3)]
    filler = " ".join(["word"] * 100)

    def sections_for(topics, claims_by_topic):
        return {
            topic.id: [
                [
                    _segment(
                        f"Topic {n} fact is here. {filler}",
                        [str(claims_by_topic[topic.id][0].id)],
                    )
                ]
            ]
            for n, topic in enumerate(topics)
        }

    job, topics, segments = await _generate(db_session, monkeypatch, specs, sections_for, 60_000)

    assert job.status == "succeeded", job.error
    assert job.result["target_fit"]["within_tolerance"] is False
    assert {s.topic_id for s in segments} >= {topic.id for topic in topics}


# --- every topic keeps a meaningful share while a script is fitted (2026-10-29) ------------------
#
# Regression: fitting a 15-topic, 2-minute heart lesson from 184 s to 115 s left five topics with
# 3.1-4.6 s each - the cut always took the latest passage of the longest section, whatever it left
# a topic with.


def test_fitting_keeps_every_topic_at_the_floor_before_cutting_further():
    passages = [
        _p("a", 3_000, "A"),
        _p("a", 3_000, "A"),
        _p("a", 3_000, "A"),
        _p("b", 4_000, "B"),
        _p("b", 4_000, "B"),
        _p("end", 1_000),
    ]
    without_floor = trim_to_ceiling(passages, 14_000)
    assert without_floor.removed == (2, 4)  # B is left with 4 s

    with_floor = trim_to_ceiling(passages, 14_000, topic_floor_ms=5_000, relax_above_ms=16_100)
    assert with_floor.removed == (2,)  # A keeps 6 s, B keeps 8 s
    assert with_floor.total_ms == 15_000 <= 16_100
    assert with_floor.floor_relaxed is False


def test_the_floor_is_given_up_only_to_get_within_the_tolerance():
    passages = [_p("a", 4_000, "A"), _p("a", 4_000, "A"), _p("b", 6_000, "B"), _p("end", 1_000)]
    trim = trim_to_ceiling(passages, 10_000, topic_floor_ms=5_000, relax_above_ms=11_500)
    assert trim.removed == (1,)  # A drops to 4 s: nothing else could go, and 15 s > 11.5 s
    assert trim.total_ms == 11_000
    assert trim.floor_relaxed is True


def test_a_passage_counts_for_its_topics_by_the_claims_it_cites():
    # A passage citing two of A's claims and one of B's gives A two thirds of its time.
    shared = PassageCost(
        section="a",
        duration_ms=9_000,
        explains=frozenset({"A", "B"}),
        time_shares=(("A", 2 / 3), ("B", 1 / 3)),
    )
    passages = [_p("b", 4_000, "B"), shared, _p("a", 3_000, "A"), _p("end", 1_000)]
    # Removing the A-only passage leaves A 6 s (>= 5 s); removing B's own leaves B 3 s (< 5 s).
    trim = trim_to_ceiling(passages, 14_000, topic_floor_ms=5_000, relax_above_ms=16_000)
    assert trim.removed == (2,)
