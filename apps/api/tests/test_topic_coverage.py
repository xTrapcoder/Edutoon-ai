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


# --- a heading is not proof of content --------------------------------------------------------


def test_a_heading_with_another_topics_facts_under_it_is_off_topic_and_insufficient():
    """Regression (NISM-Series-XXI-A, 2026-10-26): "Taxation in PMS" was given two investor-goal
    claims and its only passage narrated them. Counting the claims for the topic they were given to
    made Taxation look covered; counted for the topic they belong to, it is not."""
    investments, taxation = _topic("Investments and Securities Markets"), _topic("Taxation in PMS")
    goal1, goal2, tax1 = uuid4(), uuid4(), uuid4()
    texts = {
        goal1: "Investors pursue capital preservation to minimize the risk of losing their "
        "initial investment.",
        goal2: "Current income is sought by investors who need regular payments from their "
        "investments.",
        tax1: "Long-term capital gains on equity investments in PMS are taxed at 12.5%.",
    }
    kwargs = dict(
        inventory=[investments, taxation],
        lesson_topic_ids=[investments.id, taxation.id],
        # what the old placement gave each topic
        topic_claims={investments.id: [], taxation.id: [goal1, goal2, tax1]},
        claim_texts=texts,
        segments=[
            _segment(0, investments.id, (), 6_000),
            _segment(1, taxation.id, (goal1, goal2), 5_000),
        ],
        rendered_output=False,
    )

    trusting = assess_coverage(**kwargs)  # type: ignore[arg-type]
    checked = assess_coverage(
        **kwargs,  # type: ignore[arg-type]
        claim_extracted_for={goal1: investments.id, goal2: investments.id, tax1: taxation.id},
        lesson_title="Series XXI A PMS Distributors Certifications",
    )

    # Without provenance the investor-goal passage counts for Taxation.
    assert {t.title: t.claims_narrated for t in trusting.topics}["Taxation in PMS"] == 2
    by_title = {t.title: t for t in checked.topics}
    assert by_title["Taxation in PMS"].coverage == "insufficient"
    assert by_title["Taxation in PMS"].claims_narrated == 0
    assert by_title["Taxation in PMS"].off_topic_segment_indexes == (1,)
    assert by_title["Investments and Securities Markets"].claims_narrated == 2
    assert [(o.segment_index, o.topic_title, o.explains_titles) for o in checked.off_topic] == [
        (1, "Taxation in PMS", ("Investments and Securities Markets",))
    ]
    assert not checked.complete


def test_a_concept_named_with_another_concepts_claim_makes_the_report_incomplete():
    levels = _topic("Software Testing Levels")
    claim = uuid4()
    report = assess_coverage(
        inventory=[levels],
        lesson_topic_ids=[levels.id],
        topic_claims={levels.id: [claim]},
        claim_texts={
            claim: "System testing is a level of testing where the integrated system is tested "
            "as a whole."
        },
        segments=[
            CoverageSegment(
                id=uuid4(),
                index=0,
                topic_id=levels.id,
                claim_ids=(claim,),
                duration_ms=30_000,
                measured=True,
                scene_count=1,
                rendered=False,
                narration_text="Next, we have integration testing. This checks how modules work.",
            )
        ],
        rendered_output=False,
        claim_extracted_for={claim: levels.id},
        lesson_title="Software Verification, Validation and Testing",
    )

    assert [(c.segment_index, c.concepts) for c in report.concept_mismatches] == [
        (0, ("integration testing",))
    ]
    assert not report.complete
