"""A script is never longer than the longest video that can be made (``domain.script_ceiling``)."""

from __future__ import annotations

import pytest

from edutoon.domain.script_ceiling import PassageCost, trim_to_ceiling
from edutoon.services import scripts as scripts_service
from tests.test_services_scripts import _mock_llm, _project_with_topics, _segment

pytestmark = pytest.mark.provider_mocked


def _p(section: str, ms: int, *explains: str, removable: bool = True) -> PassageCost:
    return PassageCost(
        section=section, duration_ms=ms, explains=frozenset(explains), removable=removable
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
