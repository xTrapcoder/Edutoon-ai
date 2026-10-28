"""The topic-coverage report (``domain.topic_coverage``, ``services.topic_coverage``)."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from edutoon.domain.topic_coverage import (
    CoverageSegment,
    InventoryTopic,
    assess_coverage,
    is_definition,
)
from edutoon.repositories import project_topics as project_topics_repo
from edutoon.services import scripts as scripts_service
from edutoon.services import topic_coverage as topic_coverage_service
from tests.test_services_scripts import _mock_llm, _on_target, _project_with_topics

# The service test generates a script with a stand-in writer (``_mock_llm``).
pytestmark = pytest.mark.provider_mocked


def _topic(title: str, status: str = "accepted") -> InventoryTopic:
    return InventoryTopic(
        id=uuid4(), title=title, parent_id=None, depth=0, status=status, origin="source"
    )


def _segment(
    index: int,
    topic_id: UUID | None,
    claims: tuple[UUID, ...],
    ms: int,
    *,
    scenes: int = 1,
    rendered: bool = False,
) -> CoverageSegment:
    return CoverageSegment(
        id=uuid4(),
        index=index,
        topic_id=topic_id,
        claim_ids=claims,
        duration_ms=ms,
        measured=True,
        scene_count=scenes,
        rendered=rendered,
    )


def test_definitions_are_recognised():
    assert is_definition("A portfolio manager is a person who manages money.")
    assert is_definition("Churning refers to excessive trading.")
    assert not is_definition("Fees were raised in 2020.")


def test_every_class_is_decided_from_what_was_narrated_never_from_a_title():
    full, concise, named, missing, rejected = (
        _topic("Full"),
        _topic("Concise"),
        _topic("Named only"),
        _topic("Missing"),
        _topic("Rejected", "rejected"),
    )
    claims = {t.id: [uuid4(), uuid4(), uuid4()] for t in (full, concise, named, missing)}
    texts = {claims[full.id][0]: "Full is a thing that does X."}
    segments = [
        _segment(0, full.id, tuple(claims[full.id]), 24_000),
        _segment(1, concise.id, (claims[concise.id][0],), 8_000),
        # A hand-off filed under the topic, citing nothing: the topic is named, not explained.
        _segment(2, named.id, (), 3_000),
    ]

    report = assess_coverage(
        inventory=[full, concise, named, missing, rejected],
        lesson_topic_ids=[full.id, concise.id, named.id, missing.id],
        topic_claims=claims,
        claim_texts=texts,
        segments=segments,
        rendered_output=False,
    )

    by_title = {t.title: t for t in report.topics}
    assert by_title["Full"].coverage == "full"
    assert by_title["Full"].definition_narrated is True
    assert by_title["Concise"].coverage == "concise"
    assert by_title["Named only"].coverage == "insufficient"
    assert by_title["Missing"].coverage == "missing"
    assert by_title["Rejected"].coverage == "excluded"
    assert dict(report.counts) == {
        "full": 1,
        "concise": 1,
        "insufficient": 1,
        "missing": 1,
        "excluded": 1,
    }
    assert report.complete is False


def test_a_passage_citing_two_topics_divides_its_time_between_them():
    a, b = _topic("A"), _topic("B")
    ca, cb = uuid4(), uuid4()
    report = assess_coverage(
        inventory=[a, b],
        lesson_topic_ids=[a.id, b.id],
        topic_claims={a.id: [ca], b.id: [cb]},
        claim_texts={},
        segments=[_segment(0, a.id, (ca, ca, cb), 9_000)],
        rendered_output=False,
    )
    times = {t.title: t.narration_ms for t in report.topics}
    assert times == {"A": 6_000, "B": 3_000}


def test_a_missing_definition_keeps_a_topic_from_counting_as_full():
    t = _topic("Churning")
    c = [uuid4() for _ in range(4)]
    report = assess_coverage(
        inventory=[t],
        lesson_topic_ids=[t.id],
        topic_claims={t.id: c},
        claim_texts={c[3]: "Churning refers to excessive trading."},
        segments=[_segment(0, t.id, tuple(c[:3]), 30_000)],
        rendered_output=False,
    )
    assert report.topics[0].coverage == "concise"
    assert "Its definition is not narrated." in report.topics[0].reasons


def test_complete_needs_scenes_and_once_rendered_every_scene_in_the_video():
    t = _topic("T")
    c = [uuid4() for _ in range(3)]
    args = dict(inventory=[t], lesson_topic_ids=[t.id], topic_claims={t.id: c}, claim_texts={})
    no_scenes = assess_coverage(
        **args, segments=[_segment(0, t.id, tuple(c), 30_000, scenes=0)], rendered_output=False
    )
    unrendered = assess_coverage(
        **args, segments=[_segment(0, t.id, tuple(c), 30_000)], rendered_output=True
    )
    done = assess_coverage(
        **args,
        segments=[_segment(0, t.id, tuple(c), 30_000, rendered=True)],
        rendered_output=True,
    )
    assert (no_scenes.complete, unrendered.complete, done.complete) == (False, False, True)


async def test_the_service_reports_a_generated_script_topic_by_topic(db_session, monkeypatch):
    owner, project, topics, claims_by_topic = await _project_with_topics(
        db_session,
        [
            ("Light reactions", ["Chlorophyll is a pigment that absorbs light."]),
            ("Calvin cycle", ["Carbon is fixed in the stroma."]),
        ],
    )
    rejected = await project_topics_repo.create(
        db_session,
        project_id=project.id,
        title="Acid rain",
        status="rejected",
        origin="source",
        position=99,
    )
    a, b = topics
    enq = await scripts_service.enqueue_script_generation(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key="k"
    )
    llm, _, _ = _mock_llm(
        monkeypatch,
        sections_by_topic={
            a.id: [[_on_target([str(claims_by_topic[a.id][0].id)], duration_ms=150_000)]],
            b.id: [[_on_target([str(claims_by_topic[b.id][0].id)], duration_ms=150_000)]],
        },
    )
    job = await scripts_service.run_generate_script_job(db_session, llm, job_id=enq.job.id)
    assert job.status == "succeeded", job.error

    coverage = await topic_coverage_service.get_script_coverage(
        db_session, project_id=project.id, owner_id=owner.id, script_id=enq.script.id
    )

    by_title = {t.title: t for t in coverage.report.topics}
    assert by_title["Light reactions"].claims_narrated == 1
    assert by_title["Light reactions"].definition_narrated is True
    assert by_title["Calvin cycle"].claims_narrated == 1
    assert by_title["Acid rain"].coverage == "excluded"
    assert by_title["Light reactions"].scene_count == 0  # no storyboard yet
    assert coverage.report.complete is False  # nothing has scenes yet
    assert coverage.report.lesson_topic_count == 2
    assert rejected.id in {t.topic_id for t in coverage.report.topics}
